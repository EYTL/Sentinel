variable "region" {
  description = "AWS region for the state bucket. Mumbai, same as everything else."
  type        = string
  default     = "ap-south-1"
}

variable "alert_email" {
  description = "Where the budget alerts go. Set it in terraform.tfvars, never commit it."
  type        = string

  validation {
    condition     = can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", var.alert_email))
    error_message = "alert_email must be an email address."
  }
}

variable "monthly_budget_usd" {
  description = "Monthly spend (in USD, before credits) at which AWS Budgets emails you."
  type        = number
  default     = 5

  validation {
    condition     = var.monthly_budget_usd > 0 && var.monthly_budget_usd <= 100
    error_message = "Pick a small budget between 1 and 100 USD."
  }
}
