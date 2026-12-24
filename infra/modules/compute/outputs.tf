output "instance_id" {
  value = aws_instance.this.id
}

output "public_ip" {
  description = "Changes if the instance is stopped and started (no Elastic IP on purpose: a detached one is billed)."
  value       = aws_instance.this.public_ip
}

output "instance_role_name" {
  value = aws_iam_role.instance.name
}
