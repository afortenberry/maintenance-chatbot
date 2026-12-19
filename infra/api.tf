# ---------------------------------------------------------------
# Public chat API for the website widget:
#   POST /chat -> chat proxy Lambda -> Lex RecognizeText (prod alias)
# HTTP API (cheaper and simpler than REST API) with CORS + throttling.
# ---------------------------------------------------------------
data "archive_file" "proxy" {
  type        = "zip"
  source_file = "${path.module}/../src/chat_proxy.py"
  output_path = "${path.module}/build/chat_proxy.zip"
}

resource "aws_cloudwatch_log_group" "proxy" {
  name              = "/aws/lambda/${var.project}-chat-proxy"
  retention_in_days = 7
}

resource "aws_lambda_function" "proxy" {
  function_name    = "${var.project}-chat-proxy"
  role             = aws_iam_role.proxy.arn
  runtime          = "python3.13"
  handler          = "chat_proxy.lambda_handler"
  filename         = data.archive_file.proxy.output_path
  source_code_hash = data.archive_file.proxy.output_base64sha256
  timeout          = 10
  memory_size      = 128

  environment {
    variables = {
      BOT_ID       = local.bot_id
      BOT_ALIAS_ID = local.prod_alias_id
    }
  }

  depends_on = [aws_cloudwatch_log_group.proxy]
}

resource "aws_apigatewayv2_api" "chat" {
  name          = "${var.project}-api"
  protocol_type = "HTTP"

  cors_configuration {
    allow_origins = var.allowed_origins
    allow_methods = ["POST", "OPTIONS"]
    allow_headers = ["content-type"]
    max_age       = 3600
  }
}

resource "aws_apigatewayv2_integration" "chat" {
  api_id                 = aws_apigatewayv2_api.chat.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.proxy.invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "chat" {
  api_id    = aws_apigatewayv2_api.chat.id
  route_key = "POST /chat"
  target    = "integrations/${aws_apigatewayv2_integration.chat.id}"
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.chat.id
  name        = "$default"
  auto_deploy = true

  # Throttling: at most 2 requests/second sustained, bursts of 5.
  default_route_settings {
    throttling_rate_limit  = 2
    throttling_burst_limit = 5
  }
}

resource "aws_lambda_permission" "api" {
  statement_id  = "AllowApiGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.proxy.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.chat.execution_arn}/*/*/chat"
}

# Proxy role: may only send text to the prod alias of this bot.
resource "aws_iam_role" "proxy" {
  name               = "${var.project}-chat-proxy"
  assume_role_policy = data.aws_iam_policy_document.lambda_trust.json
}

data "aws_iam_policy_document" "proxy" {
  statement {
    sid       = "TalkToBot"
    actions   = ["lex:RecognizeText"]
    resources = [local.prod_alias_arn]
  }

  statement {
    sid       = "WriteLogs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.proxy.arn}:*"]
  }
}

resource "aws_iam_role_policy" "proxy" {
  name   = "chat-proxy"
  role   = aws_iam_role.proxy.id
  policy = data.aws_iam_policy_document.proxy.json
}
