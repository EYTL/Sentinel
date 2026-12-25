output "state_bucket" {
  description = "Put this name in infra/envs/dev/backend.hcl as bucket = \"...\"."
  value       = aws_s3_bucket.state.bucket
}

output "budget_name" {
  description = "The budget that emails you. Check it in Billing > Budgets."
  value       = aws_budgets_budget.monthly.name
}
