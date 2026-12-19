data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

# ---------------------------------------------------------------
# DynamoDB: maintenance tickets. On-demand = $0 when idle.
# ---------------------------------------------------------------
resource "aws_dynamodb_table" "tickets" {
  name         = "${var.project}-tickets"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "ticket_id"

  attribute {
    name = "ticket_id"
    type = "S"
  }

  # Demo tickets carry an expires_at timestamp; DynamoDB deletes them for free.
  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }
}

# ---------------------------------------------------------------
# Lambda: business logic Lex calls once it has collected the details.
# ---------------------------------------------------------------
data "archive_file" "lambda" {
  type        = "zip"
  source_file = "${path.module}/../src/handler.py"
  output_path = "${path.module}/build/handler.zip"
}

resource "aws_cloudwatch_log_group" "lambda" {
  name              = "/aws/lambda/${var.project}"
  retention_in_days = 7
}

resource "aws_lambda_function" "fulfillment" {
  function_name    = var.project
  role             = aws_iam_role.lambda.arn
  runtime          = "python3.13"
  handler          = "handler.lambda_handler"
  filename         = data.archive_file.lambda.output_path
  source_code_hash = data.archive_file.lambda.output_base64sha256
  timeout          = 10
  memory_size      = 128

  environment {
    variables = {
      TABLE_NAME      = aws_dynamodb_table.tickets.name
      EMERGENCY_PHONE = var.emergency_phone
      TICKET_TTL_DAYS = tostring(var.ticket_ttl_days)
    }
  }

  depends_on = [aws_cloudwatch_log_group.lambda]
}

# ---------------------------------------------------------------
# Lex V2 bot: defined in lex-bot.yaml (intents, slots, prompts).
# ---------------------------------------------------------------
resource "aws_cloudformation_stack" "bot" {
  name          = "${var.project}-bot"
  template_body = file("${path.module}/lex-bot.yaml")

  parameters = {
    BotName              = var.project
    BotRoleArn           = aws_iam_role.lex.arn
    FulfillmentLambdaArn = aws_lambda_function.fulfillment.arn
  }
}

locals {
  bot_id         = aws_cloudformation_stack.bot.outputs["BotId"]
  prod_alias_id  = aws_cloudformation_stack.bot.outputs["ProdAliasId"]
  prod_alias_arn = aws_cloudformation_stack.bot.outputs["ProdAliasArn"]
  # Every Lex V2 bot has a built-in test alias with this fixed ID.
  test_alias_id = "TSTALIASID"
}

# Allow only this bot's test alias to invoke the Lambda.
resource "aws_lambda_permission" "lex" {
  statement_id  = "AllowLexInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.fulfillment.function_name
  principal     = "lexv2.amazonaws.com"
  source_arn    = "arn:aws:lex:${data.aws_region.current.region}:${data.aws_caller_identity.current.account_id}:bot-alias/${local.bot_id}/${local.test_alias_id}"
}

# The prod alias (used by the website) also needs permission to call the Lambda.
resource "aws_lambda_permission" "lex_prod" {
  statement_id  = "AllowLexProdInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.fulfillment.function_name
  principal     = "lexv2.amazonaws.com"
  source_arn    = local.prod_alias_arn
}
