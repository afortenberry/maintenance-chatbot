output "bot_id" {
  value = local.bot_id
}

output "console_url" {
  description = "Open this, click maintenance-chatbot, then Intents and the Test button"
  value       = "https://${data.aws_region.current.region}.console.aws.amazon.com/lexv2/home?region=${data.aws_region.current.region}#bots"
}

output "cli_test_example" {
  description = "Chat with the bot from PowerShell"
  value       = "aws lexv2-runtime recognize-text --bot-id ${local.bot_id} --bot-alias-id ${local.test_alias_id} --locale-id en_US --session-id demo1 --text \"my sink is leaking\" --query \"messages[].content\""
}

output "tickets_table" {
  value = aws_dynamodb_table.tickets.name
}

output "chat_api_url" {
  description = "Send this to Claude to wire up the website widget"
  value       = "${aws_apigatewayv2_api.chat.api_endpoint}/chat"
}
