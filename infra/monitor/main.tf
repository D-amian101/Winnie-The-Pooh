# The private server with the collector, database and dashboard. Use a different
# AWS account from the sensor's.

variable "sensor_account_id" {
  description = "The 12-digit number of the sensor's AWS account. It may write its traffic records here."
  type        = string
  validation {
    condition     = can(regex("^[0-9]{12}$", var.sensor_account_id))
    error_message = "This must be 12 digits, without dashes."
  }
}

variable "admin_ssh_public_key" {
  description = "Your own SSH public key. SSH only works through the VPN."
  type        = string
}

variable "vpn_devices" {
  description = "The WireGuard public key of each device that may see the dashboard. Add new ones at the end."
  type        = list(object({ name = string, public_key = string }))
  validation {
    condition     = length(var.vpn_devices) > 0 && alltrue([for d in var.vpn_devices : can(regex("^[A-Za-z0-9+/]{43}=$", d.public_key)) && can(regex("^[A-Za-z0-9 _-]+$", d.name))])
    error_message = "Add at least one device. Each public key has 44 characters and ends in =."
  }
}

variable "alert_email" {
  description = "Gets a mail when this account costs more than expected."
  type        = string
}

variable "monthly_budget_usd" {
  description = "Sends a mail near this amount. AWS does not stop anything by itself."
  type        = number
  default     = 25
}

locals {
  user_data = templatefile("${path.module}/user-data.sh.tftpl", {
    ssh_key = trimspace(var.admin_ssh_public_key)
    devices = var.vpn_devices
  })
}

data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"] # Canonical, who make Ubuntu
  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-arm64-server-*"]
  }
}

resource "aws_vpc" "monitor" {
  cidr_block = "10.30.0.0/24"
  tags       = { Name = "honeypot-monitor" }
}

resource "aws_default_security_group" "unused" {
  vpc_id = aws_vpc.monitor.id
}

resource "aws_internet_gateway" "monitor" {
  vpc_id = aws_vpc.monitor.id
}

resource "aws_subnet" "monitor" {
  vpc_id     = aws_vpc.monitor.id
  cidr_block = "10.30.0.0/26"
}

resource "aws_route_table" "monitor" {
  vpc_id = aws_vpc.monitor.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.monitor.id
  }
}

resource "aws_route_table_association" "monitor" {
  subnet_id      = aws_subnet.monitor.id
  route_table_id = aws_route_table.monitor.id
}

# Only the VPN is open. WireGuard doesn't answer anyone without the right key,
# so a port scan finds nothing. SSH and the dashboard are reached through it.
resource "aws_security_group" "monitor" {
  name        = "honeypot-monitor"
  description = "VPN in, updates and log collection out"
  vpc_id      = aws_vpc.monitor.id
  ingress {
    description = "WireGuard"
    from_port   = 51820
    to_port     = 51820
    protocol    = "udp"
    cidr_blocks = ["0.0.0.0/0"]
  }
  dynamic "egress" {
    for_each = { "Updates" = 80, "Updates, AWS and phone alerts" = 443, "Log collection" = 52022 }
    content {
      description = egress.key
      from_port   = egress.value
      to_port     = egress.value
      protocol    = "tcp"
      cidr_blocks = ["0.0.0.0/0"]
    }
  }
}

resource "aws_eip" "monitor" {
  domain     = "vpc"
  depends_on = [aws_internet_gateway.monitor]
}

resource "aws_eip_association" "monitor" {
  allocation_id = aws_eip.monitor.id
  instance_id   = aws_instance.monitor.id
}

resource "aws_instance" "monitor" {
  ami                    = data.aws_ami.ubuntu.id
  instance_type          = "t4g.small"
  subnet_id              = aws_subnet.monitor.id
  vpc_security_group_ids = [aws_security_group.monitor.id]
  # Needed to download updates before the fixed address is attached.
  associate_public_ip_address = true
  iam_instance_profile        = aws_iam_instance_profile.monitor.name
  user_data_base64            = base64gzip(local.user_data)
  metadata_options {
    http_tokens                 = "required"
    http_put_response_hop_limit = 2 # the flow log reader runs in a container
  }
  credit_specification {
    cpu_credits = "standard"
  }
  root_block_device {
    volume_type = "gp3"
    volume_size = 30
    encrypted   = true
  }
  # This server holds your data. A newer Ubuntu image must not silently replace it.
  lifecycle {
    ignore_changes = [ami, user_data_base64, associate_public_ip_address]
  }
  depends_on = [aws_route_table_association.monitor]
  tags       = { Name = "honeypot-monitor" }
}

# Traffic records from the sensor's account.
resource "aws_s3_bucket" "flow_logs" {
  bucket_prefix = "honeypot-flow-logs-"
}

resource "aws_s3_bucket_public_access_block" "flow_logs" {
  bucket                  = aws_s3_bucket.flow_logs.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "flow_logs" {
  bucket = aws_s3_bucket.flow_logs.id
  rule {
    id     = "delete-after-90-days"
    status = "Enabled"
    filter {}
    expiration {
      days = 90
    }
  }
}

data "aws_iam_policy_document" "flow_logs" {
  dynamic "statement" {
    for_each = {
      "s3:PutObject"    = "${aws_s3_bucket.flow_logs.arn}/AWSLogs/${var.sensor_account_id}/*"
      "s3:GetBucketAcl" = aws_s3_bucket.flow_logs.arn
    }
    content {
      actions   = [statement.key]
      resources = [statement.value]
      principals {
        type        = "Service"
        identifiers = ["delivery.logs.amazonaws.com"]
      }
      condition {
        test     = "StringEquals"
        variable = "aws:SourceAccount"
        values   = [var.sensor_account_id]
      }
      condition {
        test     = "ArnLike"
        variable = "aws:SourceArn"
        values   = ["arn:aws:logs:*:${var.sensor_account_id}:*"]
      }
      dynamic "condition" {
        for_each = statement.key == "s3:PutObject" ? [1] : []
        content {
          test     = "StringEquals"
          variable = "s3:x-amz-acl"
          values   = ["bucket-owner-full-control"]
        }
      }
    }
  }
}

resource "aws_s3_bucket_policy" "flow_logs" {
  bucket     = aws_s3_bucket.flow_logs.id
  policy     = data.aws_iam_policy_document.flow_logs.json
  depends_on = [aws_s3_bucket_public_access_block.flow_logs]
}

# The server may read those records and nothing else in AWS.
data "aws_iam_policy_document" "ec2" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

data "aws_iam_policy_document" "read_flow_logs" {
  statement {
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.flow_logs.arn]
  }
  statement {
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.flow_logs.arn}/*"]
  }
}

resource "aws_iam_role" "monitor" {
  name_prefix        = "honeypot-monitor-"
  assume_role_policy = data.aws_iam_policy_document.ec2.json
}

resource "aws_iam_role_policy" "monitor" {
  name   = "read-flow-logs"
  role   = aws_iam_role.monitor.id
  policy = data.aws_iam_policy_document.read_flow_logs.json
}

resource "aws_iam_instance_profile" "monitor" {
  name_prefix = "honeypot-monitor-"
  role        = aws_iam_role.monitor.name
}

resource "aws_budgets_budget" "monitor" {
  name         = "honeypot-monitor"
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"
  dynamic "notification" {
    for_each = { ACTUAL = 80, FORECASTED = 100 }
    content {
      comparison_operator        = "GREATER_THAN"
      notification_type          = notification.key
      threshold                  = notification.value
      threshold_type             = "PERCENTAGE"
      subscriber_email_addresses = [var.alert_email]
    }
  }
}

output "monitor_ip" {
  description = "monitor_ip for infra/sensor, and the Endpoint in your WireGuard app (port 51820)"
  value       = aws_eip.monitor.public_ip
}

output "flow_log_bucket_arn" {
  description = "flow_log_bucket_arn for infra/sensor"
  value       = aws_s3_bucket.flow_logs.arn
}

output "instance_id" {
  value = aws_instance.monitor.id
}

output "region" {
  value = var.region
}

output "aws_profile" {
  value = var.aws_profile
}
