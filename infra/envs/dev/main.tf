# envs/dev: the one environment. Wires the modules together.
#
# Floors (see the apply guide):
#   Floor 2  everything false          -> network only
#   Floor 3  enable_compute  = true    -> + ECR, log group, EC2 instance
#   Floor 5  enable_pipeline = true    -> + GitHub OIDC deploy role
#   Floor 6  enable_alarms   = true    -> + SNS email and alarms

locals {
  name = "sentinel"
  tags = {
    project    = "sentinel"
    managed_by = "terraform"
    env        = "dev"
  }
}

module "network" {
  source = "../../modules/network"

  name              = local.name
  availability_zone = var.availability_zone
  my_ip_cidr        = var.my_ip_cidr
}

module "registry" {
  source = "../../modules/registry"
  count  = var.enable_compute ? 1 : 0
}

module "observability" {
  source = "../../modules/observability"
  count  = var.enable_compute ? 1 : 0

  alarms_enabled = var.enable_alarms
  alert_email    = var.alert_email
  instance_id    = module.compute[0].instance_id
}

module "compute" {
  source = "../../modules/compute"
  count  = var.enable_compute ? 1 : 0

  name                = local.name
  instance_type       = var.instance_type
  subnet_id           = module.network.public_subnet_id
  security_group_id   = module.network.app_security_group_id
  ecr_repository_arns = module.registry[0].repository_arns
  log_group_name      = module.observability[0].log_group_name
  tags                = local.tags
}

module "github_oidc" {
  source = "../../modules/github_oidc"
  count  = var.enable_compute && var.enable_pipeline ? 1 : 0

  name                 = local.name
  github_repo          = var.github_repo
  github_owner_id      = var.github_owner_id
  github_repo_id       = var.github_repo_id
  create_oidc_provider = var.create_oidc_provider
  ecr_repository_arns  = module.registry[0].repository_arns
}
