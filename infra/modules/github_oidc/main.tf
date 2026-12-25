# github_oidc: lets GitHub Actions get short-lived AWS credentials without any stored access key.
#
# How it works: on every run, GitHub signs a token that says which repo and branch the run is for.
# AWS checks that signature against this OIDC provider, and lets the run assume the role below only
# if the token says repo EYTL/Sentinel, branch main. A fork, another branch or a pull request can't.

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}
data "aws_partition" "current" {}

locals {
  account_id   = data.aws_caller_identity.current.account_id
  region       = data.aws_region.current.region
  partition    = data.aws_partition.current.partition
  provider_url = "token.actions.githubusercontent.com"

  # Repositories created after July 15, 2026 put the owner's and the repo's numeric ids in the token:
  #   repo:EYTL@<owner id>/Sentinel@<repo id>:ref:refs/heads/main
  # The ids never change, so someone who later takes over a freed-up name can't assume this role.
  # https://docs.github.com/en/actions/reference/security/oidc#immutable-subject-claims
  owner_name = split("/", var.github_repo)[0]
  repo_name  = split("/", var.github_repo)[1]
  subject    = "repo:${local.owner_name}@${var.github_owner_id}/${local.repo_name}@${var.github_repo_id}:ref:refs/heads/${var.github_branch}"
}

# One GitHub OIDC provider per AWS account. If your account already has one (from another
# project), set create_oidc_provider = false and this module reuses it.
resource "aws_iam_openid_connect_provider" "github" {
  count = var.create_oidc_provider ? 1 : 0

  url            = "https://${local.provider_url}"
  client_id_list = ["sts.amazonaws.com"]
  # No thumbprint_list: AWS verifies GitHub's certificate itself for this provider.
}

data "aws_iam_openid_connect_provider" "github" {
  count = var.create_oidc_provider ? 0 : 1
  url   = "https://${local.provider_url}"
}

locals {
  oidc_provider_arn = var.create_oidc_provider ? aws_iam_openid_connect_provider.github[0].arn : data.aws_iam_openid_connect_provider.github[0].arn
}

resource "aws_iam_role" "deploy" {
  name                 = "${var.name}-github-deploy"
  description          = "Assumed by GitHub Actions in ${var.github_repo} on ${var.github_branch} only"
  max_session_duration = 3600

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Federated = local.oidc_provider_arn }
      Action    = "sts:AssumeRoleWithWebIdentity"
      Condition = {
        StringEquals = {
          "${local.provider_url}:aud" = "sts.amazonaws.com"
          # Exact match, no wildcard: only pushes to main (and runs started from main) qualify.
          "${local.provider_url}:sub" = local.subject
        }
      }
    }]
  })
}

# What a deploy run may do, and nothing else.
resource "aws_iam_role_policy" "deploy" {
  name = "${var.name}-deploy"
  role = aws_iam_role.deploy.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "EcrLogin"
        Effect   = "Allow"
        Action   = "ecr:GetAuthorizationToken"
        Resource = "*" # no resource-level scoping for this action
      },
      {
        Sid    = "PushToOurRepos"
        Effect = "Allow"
        Action = [
          "ecr:BatchCheckLayerAvailability",
          "ecr:BatchGetImage",
          "ecr:CompleteLayerUpload",
          "ecr:DescribeImages",
          "ecr:GetDownloadUrlForLayer",
          "ecr:InitiateLayerUpload",
          "ecr:PutImage",
          "ecr:UploadLayerPart",
        ]
        Resource = var.ecr_repository_arns
      },
      {
        Sid      = "FindTheInstance"
        Effect   = "Allow"
        Action   = "ec2:DescribeInstances"
        Resource = "*" # Describe* actions can't be scoped to resources
      },
      {
        # Run a shell command only through AWS's standard RunShellScript document...
        Sid      = "RunShellScriptDocument"
        Effect   = "Allow"
        Action   = "ssm:SendCommand"
        Resource = "arn:${local.partition}:ssm:${local.region}::document/AWS-RunShellScript"
      },
      {
        # ...and only on instances tagged app = sentinel.
        Sid      = "OnlyOnSentinelInstances"
        Effect   = "Allow"
        Action   = "ssm:SendCommand"
        Resource = "arn:${local.partition}:ec2:${local.region}:${local.account_id}:instance/*"
        Condition = {
          StringEquals = { "ssm:resourceTag/app" = "sentinel" }
        }
      },
      {
        Sid    = "ReadCommandResults"
        Effect = "Allow"
        Action = [
          "ssm:GetCommandInvocation",
          "ssm:ListCommandInvocations",
        ]
        Resource = "*"
      },
    ]
  })
}
