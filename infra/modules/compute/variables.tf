variable "name" {
  description = "Prefix for resource names."
  type        = string
}

variable "instance_type" {
  description = "Instance size. Pick one marked \"Free tier eligible\" in the EC2 console for your account."
  type        = string
}

variable "architecture" {
  description = "x86_64 for t2/t3 types, arm64 for t4g types. Must match the images you build."
  type        = string
  default     = "x86_64"

  validation {
    condition     = contains(["x86_64", "arm64"], var.architecture)
    error_message = "architecture must be x86_64 or arm64."
  }
}

variable "subnet_id" {
  type = string
}

variable "security_group_id" {
  type = string
}

variable "ecr_repository_arns" {
  description = "The ECR repositories the instance may pull from."
  type        = list(string)
}

variable "parameter_path" {
  description = "Parameter Store path the instance may read, e.g. /sentinel."
  type        = string
  default     = "/sentinel"
}

variable "log_group_name" {
  description = "CloudWatch log group the agent ships incidents.log to."
  type        = string
}

variable "root_volume_gb" {
  description = "Root disk size. Amazon Linux 2023 needs at least 8."
  type        = number
  default     = 8
}

variable "compose_version" {
  description = "Docker Compose plugin version installed by user_data."
  type        = string
  default     = "v2.32.4"
}

variable "tags" {
  description = "Extra tags for resources that don't get the provider's default tags (the root volume)."
  type        = map(string)
  default     = {}
}
