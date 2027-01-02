# infra: Sentinel on AWS (Gate 6, The Cloud Dungeon)

Terraform for one free-tier micro EC2 instance in Mumbai (`ap-south-1`) that runs both containers
with Docker Compose. GitHub deploys to it through a short-lived IAM role (OIDC) and SSM Run Command:
no SSH port, no SSH key, no AWS access keys stored anywhere.

**All six floors were applied on 1 January 2027.** `terraform apply` is never automatic: you run it from
your laptop, with your AWS credentials, when you decide to. CI only runs `terraform fmt -check` and `terraform validate`,
which need no AWS access at all.

```
infra/
  bootstrap/          run once by hand: AWS Budget (first!) + S3 bucket for Terraform state
  envs/dev/           the environment: calls the modules, one switch per floor
    backend.tf        S3 backend with use_lockfile (bucket name comes from backend.hcl)
    terraform.tfvars.example, backend.hcl.example   copy these; the real files are git-ignored
  modules/
    network/          VPC, one public subnet, internet gateway, security group (no port 22)
    compute/          EC2 (Amazon Linux 2023), IAM role with SSM + CloudWatch, user_data
    registry/         ECR repos sentinel + demo-service, scan on push, keep last 3, immutable tags
    github_oidc/      GitHub OIDC provider + deploy role, trusted only for EYTL/Sentinel on main
    observability/    log group (7 days), metric filters, alarms, SNS email
```

## Floors

| Floor | What you set | What gets created |
|---|---|---|
| 1 Base camp | `infra/bootstrap` apply | AWS Budget, S3 state bucket |
| 2 The map | `envs/dev`, all switches `false` | VPC, subnet, security group |
| 3 The outpost | `enable_compute = true` | ECR repos, log group, EC2 + IAM role |
| 4 Hand-carry | nothing new | you push images and run `deploy.sh` by hand |
| 5 The conveyor | `enable_pipeline = true` + GitHub variable | OIDC provider, deploy role |
| 6 The second eye | `enable_alarms = true` | SNS email topic, 3 alarms |

The full step-by-step guide, with costs and the teardown checklist, is in the "Sentinel Gate 6:
apply guide" Doc.

## Secrets

- `terraform.tfvars` (your IP and email) and `backend.hcl` (your account id) are git-ignored.
- The Telegram token goes in Parameter Store as a SecureString **you create by hand**
  (`/sentinel/telegram_bot_token`, `/sentinel/telegram_chat_id`). Terraform never creates or reads it,
  so it is never in a `.tf` file or in state. `deploy.sh` reads it on the box at deploy time.

## Teardown

```bash
cd infra/envs/dev && terraform destroy      # everything tagged project = sentinel in dev
```

Keep `bootstrap` only while you still deploy. At the very end, empty the state bucket (all versions)
and `terraform destroy` in `infra/bootstrap`.
