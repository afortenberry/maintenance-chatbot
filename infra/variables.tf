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
