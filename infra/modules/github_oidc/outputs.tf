output "deploy_role_arn" {
  description = "Set this as the AWS_DEPLOY_ROLE_ARN repository variable on GitHub."
  value       = aws_iam_role.deploy.arn
}
