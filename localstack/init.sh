#!/bin/sh
# Sprint 4, Parte F - cria, dentro do LocalStack, os recursos "AWS" do
# ICEIBank. Roda UMA vez a cada vez que o LocalStack sobe (ele nao guarda
# estado entre reinicios):
#   docker compose exec localstack sh /scripts/init.sh
set -e
CONTA=000000000000
REGIAO=us-east-1

echo "Criando topico SNS, fila SQS e a inscricao entre eles..."
awslocal sns create-topic --name iceibank-transferencias-concluidas
awslocal sqs create-queue --queue-name comprovantes
awslocal sns subscribe \
  --topic-arn arn:aws:sns:$REGIAO:$CONTA:iceibank-transferencias-concluidas \
  --protocol sqs \
  --notification-endpoint arn:aws:sqs:$REGIAO:$CONTA:comprovantes \
  --attributes RawMessageDelivery=true

echo "Criando bucket S3 e tabela DynamoDB..."
awslocal s3 mb s3://iceibank-comprovantes
awslocal dynamodb create-table \
  --table-name comprovantes \
  --attribute-definitions AttributeName=tx_id,AttributeType=S \
  --key-schema AttributeName=tx_id,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST

echo "Criando o papel (IAM) compartilhado pelas duas Lambdas..."
awslocal iam create-role \
  --role-name lambda-role \
  --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}'

echo "Criando a Lambda gerar-comprovante e ligando a fila a ela..."
awslocal lambda create-function \
  --function-name gerar-comprovante \
  --runtime python3.12 \
  --handler handler.handler \
  --role arn:aws:iam::$CONTA:role/lambda-role \
  --zip-file fileb:///serverless/gerar-comprovante.zip \
  --environment "Variables={BUCKET=iceibank-comprovantes,TABELA=comprovantes}"
awslocal lambda wait function-active-v2 --function-name gerar-comprovante
awslocal lambda create-event-source-mapping \
  --function-name gerar-comprovante \
  --event-source-arn arn:aws:sqs:$REGIAO:$CONTA:comprovantes \
  --batch-size 5 \
  --function-response-types ReportBatchItemFailures

echo "Criando a Lambda consultar-comprovante..."
awslocal lambda create-function \
  --function-name consultar-comprovante \
  --runtime python3.12 \
  --handler handler.handler \
  --role arn:aws:iam::$CONTA:role/lambda-role \
  --zip-file fileb:///serverless/consultar-comprovante.zip \
  --environment "Variables={BUCKET=iceibank-comprovantes,TABELA=comprovantes}"
awslocal lambda wait function-active-v2 --function-name consultar-comprovante

echo "Expondo consultar-comprovante num API Gateway (GET /comprovantes/{tx_id})..."
API_ID=$(awslocal apigateway create-rest-api --name iceibank-api --query 'id' --output text)
ROOT_ID=$(awslocal apigateway get-resources --rest-api-id $API_ID --query 'items[0].id' --output text)
COMPROVANTES_ID=$(awslocal apigateway create-resource \
  --rest-api-id $API_ID --parent-id $ROOT_ID --path-part comprovantes --query 'id' --output text)
TXID_RESOURCE_ID=$(awslocal apigateway create-resource \
  --rest-api-id $API_ID --parent-id $COMPROVANTES_ID --path-part "{tx_id}" --query 'id' --output text)

awslocal apigateway put-method \
  --rest-api-id $API_ID --resource-id $TXID_RESOURCE_ID \
  --http-method GET --authorization-type NONE
awslocal apigateway put-integration \
  --rest-api-id $API_ID --resource-id $TXID_RESOURCE_ID --http-method GET \
  --type AWS_PROXY --integration-http-method POST \
  --uri arn:aws:apigateway:$REGIAO:lambda:path/2015-03-31/functions/arn:aws:lambda:$REGIAO:$CONTA:function:consultar-comprovante/invocations

awslocal apigateway create-deployment --rest-api-id $API_ID --stage-name dev

echo ""
echo "Pronto. Comprovante consultavel em:"
echo "  http://localhost:4566/restapis/$API_ID/dev/_user_request_/comprovantes/<tx_id>"
