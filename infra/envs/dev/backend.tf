# State lives in the S3 bucket that infra/bootstrap created.
#
# The bucket name is NOT written here, because it contains your AWS account id. Put it in
# backend.hcl (git-ignored; copy backend.hcl.example) and run:
#   terraform init -backend-config=backend.hcl
#
# CI runs `terraform init -backend=false`, which skips this block, so validate needs no AWS access.
terraform {
  backend "s3" {
    key          = "sentinel/dev/terraform.tfstate"
    region       = "ap-south-1"
    encrypt      = true
    use_lockfile = true # S3-native lock file: two applies at once can't corrupt the state
  }
}
