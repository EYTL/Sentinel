variable "region" {
  description = "AWS region. Mumbai."
  type        = string
  default     = "ap-south-1"
}

variable "availability_zone" {
  description = "Zone for the subnet and the instance."
  type        = string
  default     = "ap-south-1a"
}

variable "my_ip_cidr" {
  description = "Your public IP as a /32 (e.g. 203.0.113.7/32). The only address that can reach the demo port."
  type        = string

  validation {
    condition     = can(cidrnetmask(var.my_ip_cidr)) && !startswith(var.my_ip_cidr, "0.0.0.0/")
    error_message = "my_ip_cidr must be a CIDR like 203.0.113.7/32, and never 0.0.0.0/0."
  }
}

variable "alert_email" {
  description = "Where alarm emails go. Set it in terraform.tfvars, never commit it."
  type        = string

  validation {
    condition     = can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", var.alert_email))
    error_message = "alert_email must be an email address."
  }
}

variable "instance_type" {
  description = "Pick the micro type the EC2 console marks \"Free tier eligible\" for your account (t3.micro or t2.micro)."
  type        = string
  default     = "t3.micro"
}

variable "github_repo" {
  description = "The only repository whose main branch may deploy."
  type        = string
  default     = "EYTL/Sentinel"
}

# Public numbers, not secrets. Look them up with:
#   curl -s https://api.github.com/repos/EYTL/Sentinel   ("id", and "id" under "owner")
variable "github_owner_id" {
  description = "Numeric GitHub id of the repository's owner."
  type        = string
  default     = "93630370"
}

variable "github_repo_id" {
  description = "Numeric GitHub id of the repository."
  type        = string
  default     = "1474173722"
}

variable "create_oidc_provider" {
  description = "Set to false if your AWS account already has a GitHub OIDC provider."
  type        = bool
  default     = true
}

# ---------------------------------------------------------------------------------------------
# One switch per Gate 6 floor. Turn them on one at a time, apply, prove the floor, move on.
# ---------------------------------------------------------------------------------------------
variable "enable_compute" {
  description = "Floor 3: the EC2 instance, its IAM role, the ECR repositories and the log group."
  type        = bool
  default     = false
}

variable "enable_pipeline" {
  description = "Floor 5: the GitHub OIDC provider and the deploy role. Needs enable_compute."
  type        = bool
  default     = false
}

variable "enable_alarms" {
  description = "Floor 6: the SNS email topic and the CloudWatch alarms. Needs enable_compute."
  type        = bool
  default     = false
}
