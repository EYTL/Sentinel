variable "name" {
  description = "Prefix for resource names."
  type        = string
}

variable "vpc_cidr" {
  description = "Address range of the VPC."
  type        = string
  default     = "10.20.0.0/16"
}

variable "public_subnet_cidr" {
  description = "Address range of the one public subnet."
  type        = string
  default     = "10.20.1.0/24"
}

variable "availability_zone" {
  description = "Zone for the subnet, e.g. ap-south-1a."
  type        = string
}

variable "my_ip_cidr" {
  description = "Your public IP as a /32, e.g. 203.0.113.7/32. Only this address can reach the demo port."
  type        = string
}

variable "demo_port" {
  description = "Port demo-service listens on."
  type        = number
  default     = 5000
}
