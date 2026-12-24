variable "repositories" {
  description = "One ECR repository per image."
  type        = list(string)
  default     = ["sentinel", "demo-service"]
}

variable "keep_images" {
  description = "How many images each repository keeps."
  type        = number
  default     = 3
}
