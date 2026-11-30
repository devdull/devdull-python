terraform {
  required_version = ">= 1.0"
}

variable "message" {
  type = string
}

output "message" {
  value = var.message
}
