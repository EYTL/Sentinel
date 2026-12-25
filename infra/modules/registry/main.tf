# registry: one private ECR repository per image. Images are tagged with the git commit SHA.

resource "aws_ecr_repository" "this" {
  for_each = toset(var.repositories)

  name = each.value

  # A SHA tag must always mean the same image, so tags can't be overwritten.
  image_tag_mutability = "IMMUTABLE"

  # ECR checks every pushed image for known vulnerabilities (basic scanning is free).
  image_scanning_configuration {
    scan_on_push = true
  }

  # Lets `terraform destroy` remove a repo that still holds images. Teardown in one command.
  force_delete = true
}

# Keep only the newest images. 3 = the running one, the one before it (for rollback) and one spare.
resource "aws_ecr_lifecycle_policy" "keep_last" {
  for_each = aws_ecr_repository.this

  repository = each.value.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep the last ${var.keep_images} images"
      selection = {
        tagStatus   = "any"
        countType   = "imageCountMoreThan"
        countNumber = var.keep_images
      }
      action = { type = "expire" }
    }]
  })
}
