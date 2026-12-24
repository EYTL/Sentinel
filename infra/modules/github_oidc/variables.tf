variable "name" {
  description = "Prefix for resource names."
  type        = string
}

variable "github_repo" {
  description = "owner/name of the only repository allowed to assume the role."
  type        = string
}

variable "github_branch" {
  description = "The only branch allowed to assume the role."
  type        = string
  default     = "main"
}

variable "create_oidc_provider" {
  description = "false if the account already has a token.actions.githubusercontent.com provider."
  type        = bool
  default     = true
}

variable "ecr_repository_arns" {
  description = "The ECR repositories the pipeline may push to."
  type        = list(string)
}
