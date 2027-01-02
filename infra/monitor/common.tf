variable "region" {
  description = "Where in the world the servers run."
  type        = string
  default     = "us-east-1"
}

variable "aws_profile" {
  description = "The name you gave this AWS account in `aws configure`."
  type        = string
}
