output "vpc_id" {
  value = module.network.vpc_id
}

output "instance_id" {
  description = "Open a shell with: aws ssm start-session --target <this id>"
  value       = var.enable_compute ? module.compute[0].instance_id : null
}

output "demo_health_url" {
  description = "Open from your own IP once the containers run."
  value       = var.enable_compute ? "http://${module.compute[0].public_ip}:5000/health" : null
}

output "ecr_repository_urls" {
  value = var.enable_compute ? module.registry[0].repository_urls : null
}

output "log_group" {
  value = var.enable_compute ? module.observability[0].log_group_name : null
}

output "deploy_role_arn" {
  description = "GitHub repo variable AWS_DEPLOY_ROLE_ARN."
  value       = var.enable_compute && var.enable_pipeline ? module.github_oidc[0].deploy_role_arn : null
}

output "alerts_topic_arn" {
  value = var.enable_compute ? module.observability[0].alerts_topic_arn : null
}
