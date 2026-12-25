output "repository_urls" {
  description = "Image name to repository URL, e.g. sentinel => 123456789012.dkr.ecr.ap-south-1.amazonaws.com/sentinel."
  value       = { for name, repo in aws_ecr_repository.this : name => repo.repository_url }
}

output "repository_arns" {
  value = [for repo in aws_ecr_repository.this : repo.arn]
}
