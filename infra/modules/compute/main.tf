# compute: the one EC2 instance that runs both containers, and the IAM role it runs as.

data "aws_region" "current" {}
data "aws_caller_identity" "current" {}
data "aws_partition" "current" {}

# The newest Amazon Linux 2023 image, looked up from AWS's public SSM parameter at plan time,
# so there is no hard-coded AMI id to go stale.
data "aws_ssm_parameter" "al2023" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-${var.architecture}"
}

locals {
  account_id = data.aws_caller_identity.current.account_id
  region     = data.aws_region.current.region
  partition  = data.aws_partition.current.partition
}

# ---------------------------------------------------------------------------------------------
# IAM: what the instance itself may do. No access keys anywhere: the instance gets short-lived
# credentials from this role through the instance profile.
# ---------------------------------------------------------------------------------------------
resource "aws_iam_role" "instance" {
  name = "${var.name}-instance"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

# Lets SSM manage the instance: Run Command (deploys) and Session Manager (a shell, no SSH).
resource "aws_iam_role_policy_attachment" "ssm_core" {
  role       = aws_iam_role.instance.name
  policy_arn = "arn:${local.partition}:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

# Lets the CloudWatch agent and Docker's awslogs driver write logs.
resource "aws_iam_role_policy_attachment" "cloudwatch_agent" {
  role       = aws_iam_role.instance.name
  policy_arn = "arn:${local.partition}:iam::aws:policy/CloudWatchAgentServerPolicy"
}

# Read-only on exactly two things: our ECR repositories, and our Parameter Store path.
resource "aws_iam_role_policy" "app_read" {
  name = "${var.name}-app-read"
  role = aws_iam_role.instance.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "EcrLogin"
        Effect   = "Allow"
        Action   = "ecr:GetAuthorizationToken"
        Resource = "*" # this action has no resource-level scoping
      },
      {
        Sid    = "EcrPullOurImages"
        Effect = "Allow"
        Action = [
          "ecr:BatchCheckLayerAvailability",
          "ecr:BatchGetImage",
          "ecr:GetDownloadUrlForLayer",
        ]
        Resource = var.ecr_repository_arns
      },
      {
        # The Telegram token lives in Parameter Store as a SecureString you create by hand.
        # Terraform never creates or reads it, so it never lands in .tf files or in state.
        Sid      = "ReadOurParameters"
        Effect   = "Allow"
        Action   = ["ssm:GetParameter", "ssm:GetParameters"]
        Resource = "arn:${local.partition}:ssm:${local.region}:${local.account_id}:parameter${var.parameter_path}/*"
      },
    ]
  })
}

resource "aws_iam_instance_profile" "instance" {
  name = "${var.name}-instance"
  role = aws_iam_role.instance.name
}

# ---------------------------------------------------------------------------------------------
# The instance.
# ---------------------------------------------------------------------------------------------
resource "aws_instance" "this" {
  ami                    = data.aws_ssm_parameter.al2023.insecure_value
  instance_type          = var.instance_type
  subnet_id              = var.subnet_id
  vpc_security_group_ids = [var.security_group_id]
  iam_instance_profile   = aws_iam_instance_profile.instance.name

  # No key_name: there is no SSH key at all. Session Manager is the only way in.

  # IMDSv2 only, and a hop limit of 1: processes on the host (Docker, the agents) can get the
  # instance's credentials, but containers can't, because Docker's network adds one more hop.
  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  root_block_device {
    volume_type           = "gp3"
    volume_size           = var.root_volume_gb
    encrypted             = true
    delete_on_termination = true
    tags                  = merge(var.tags, { Name = "${var.name}-root" })
  }

  user_data = templatefile("${path.module}/user_data.sh.tftpl", {
    region          = local.region
    log_group       = var.log_group_name
    compose_version = var.compose_version
    compose_arch    = var.architecture == "arm64" ? "aarch64" : "x86_64"
  })

  # A changed user_data script replaces the instance (it only runs on first boot).
  user_data_replace_on_change = true

  # app = sentinel is what the deploy role's ssm:SendCommand permission and the pipeline look for.
  tags = merge(var.tags, {
    Name = var.name
    app  = "sentinel"
  })

  lifecycle {
    # A newer AMI appearing in the SSM parameter shouldn't replace a running server on the next plan.
    # To move to the newest image on purpose: terraform apply -replace=module.compute[0].aws_instance.this
    ignore_changes = [ami]
  }
}
