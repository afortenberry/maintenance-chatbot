variable "region" {
  type    = string
  default = "us-east-1"
}

variable "project" {
  type    = string
  default = "maintenance-chatbot"
}

variable "emergency_phone" {
  description = "Number the bot tells residents to call in an emergency (demo value)"
  type        = string
  default     = "555-0100"
}

variable "ticket_ttl_days" {
  description = "Auto-delete demo tickets after this many days (0 = keep forever)"
  type        = number
  default     = 7
}

variable "allowed_origins" {
  description = "Websites allowed to call the chat API from a browser (CORS)"
  type        = list(string)
  default     = ["https://alvinfortenberry.com", "https://www.alvinfortenberry.com"]
}
