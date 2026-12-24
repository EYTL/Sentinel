terraform {
  required_version = ">= 1.10.0, < 2.0.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75"
    }
  }
}

provider "aws" {
  region = var.region

  # Every resource that supports tags gets these. `project = sentinel` makes the bill and the
  # teardown check easy to read: filter by it in Cost Explorer or Resource Groups.
  default_tags {
    tags = local.tags
  }
}
