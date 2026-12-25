# network: one small VPC with one public subnet. No NAT gateway on purpose: it costs money every
# hour, and the one instance has a public IP of its own for its outbound traffic.

resource "aws_vpc" "this" {
  cidr_block           = var.vpc_cidr
  enable_dns_support   = true
  enable_dns_hostnames = true # SSM and ECR endpoints are reached by name

  tags = { Name = "${var.name}-vpc" }
}

resource "aws_internet_gateway" "this" {
  vpc_id = aws_vpc.this.id
  tags   = { Name = "${var.name}-igw" }
}

resource "aws_subnet" "public" {
  vpc_id                  = aws_vpc.this.id
  cidr_block              = var.public_subnet_cidr
  availability_zone       = var.availability_zone
  map_public_ip_on_launch = true # the instance needs a public IP to reach SSM, ECR and CloudWatch

  tags = { Name = "${var.name}-public" }
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.this.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.this.id
  }

  tags = { Name = "${var.name}-public" }
}

resource "aws_route_table_association" "public" {
  subnet_id      = aws_subnet.public.id
  route_table_id = aws_route_table.public.id
}

# Every VPC comes with a "default" security group that allows traffic between its members.
# Taking it over with no rules means nothing can use it by accident.
resource "aws_default_security_group" "locked" {
  vpc_id = aws_vpc.this.id
  tags   = { Name = "${var.name}-default-locked" }
}

# The instance's security group. Inbound: only the demo port, only from your IP.
# There is NO rule for port 22: deploys and shell access go through SSM, not SSH.
resource "aws_security_group" "app" {
  name        = "${var.name}-app"
  description = "Sentinel instance: demo port from one IP, no SSH"
  vpc_id      = aws_vpc.this.id

  tags = { Name = "${var.name}-app" }
}

resource "aws_vpc_security_group_ingress_rule" "demo_from_my_ip" {
  security_group_id = aws_security_group.app.id
  description       = "demo-service /health and /break, from your IP only"
  cidr_ipv4         = var.my_ip_cidr
  ip_protocol       = "tcp"
  from_port         = var.demo_port
  to_port           = var.demo_port
}

# Outbound open: the instance pulls images from ECR, talks to SSM and CloudWatch, and sends Telegram alerts.
resource "aws_vpc_security_group_egress_rule" "all_out" {
  security_group_id = aws_security_group.app.id
  description       = "all outbound"
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
}
