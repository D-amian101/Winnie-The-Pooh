# The exposed server. Use an AWS account that holds nothing else.

variable "image_id" {
  description = "The sensor image. build-image.sh fills this in."
  type        = string
}

variable "monitor_ip" {
  description = "The monitoring server's public address. Only it may fetch logs."
  type        = string
  validation {
    condition     = can(cidrhost("${var.monitor_ip}/32", 0))
    error_message = "This must be one IPv4 address, such as 192.0.2.10."
  }
}

variable "flow_log_bucket_arn" {
  description = "Where AWS records all traffic. `tofu output` in infra/monitor prints it."
  type        = string
}

variable "open_to_internet" {
  description = "Let strangers reach the fake SSH and Telnet services. Keep it false until every go-live check passes."
  type        = bool
  default     = false
}

variable "alert_email" {
  description = "Gets a mail when this account costs more than expected."
  type        = string
}

variable "monthly_budget_usd" {
  description = "Sends a mail near this amount. AWS does not stop anything by itself."
  type        = number
  default     = 15
}

locals {
  admin_port   = 52022
  public_ports = var.open_to_internet ? [22, 23] : []
  inbound = concat(
    [{ port = local.admin_port, from = "${var.monitor_ip}/32", why = "Log collection" }],
    [for p in local.public_ports : { port = p, from = "0.0.0.0/0", why = "Honeypot" }],
  )
}

data "aws_caller_identity" "this" {}

resource "aws_vpc" "sensor" {
  cidr_block = "10.20.0.0/24"
  # Firewall rules can't block Amazon's own DNS, so data could leak out through it. Turn it off.
  enable_dns_support   = false
  enable_dns_hostnames = false
  tags                 = { Name = "honeypot-sensor" }
}

# Every network comes with a default group that allows traffic. Empty it.
resource "aws_default_security_group" "unused" {
  vpc_id = aws_vpc.sensor.id
}

resource "aws_internet_gateway" "sensor" {
  vpc_id = aws_vpc.sensor.id
}

resource "aws_subnet" "sensor" {
  vpc_id     = aws_vpc.sensor.id
  cidr_block = "10.20.0.0/26"
}

resource "aws_route_table" "sensor" {
  vpc_id = aws_vpc.sensor.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.sensor.id
  }
}

resource "aws_route_table_association" "sensor" {
  subnet_id      = aws_subnet.sensor.id
  route_table_id = aws_route_table.sensor.id
}

# The main lock. No outbound rules means the sensor can answer visitors but can
# never start a connection. Don't add an outbound rule here, for any reason.
resource "aws_security_group" "sensor" {
  name        = "honeypot-sensor"
  description = "Answers only, starts nothing"
  vpc_id      = aws_vpc.sensor.id
  egress      = []
  ingress = [for r in local.inbound : {
    description      = r.why
    from_port        = r.port
    to_port          = r.port
    protocol         = "tcp"
    cidr_blocks      = [r.from]
    ipv6_cidr_blocks = []
    prefix_list_ids  = []
    security_groups  = []
    self             = false
  }]
}

# A second lock with its own rules, in case the first is ever changed by mistake.
# It only lets out answers to visitors, who always use a port above 1023.
resource "aws_network_acl" "sensor" {
  vpc_id     = aws_vpc.sensor.id
  subnet_ids = [aws_subnet.sensor.id]
  ingress = [for i, r in local.inbound : {
    rule_no         = 100 + i
    action          = "allow"
    protocol        = "6"
    from_port       = r.port
    to_port         = r.port
    cidr_block      = r.from
    ipv6_cidr_block = null
    icmp_type       = null
    icmp_code       = null
  }]
  egress {
    rule_no    = 100
    action     = "allow"
    protocol   = "6"
    from_port  = 1024
    to_port    = 65535
    cidr_block = "0.0.0.0/0"
  }
}

# The address stays the same when the server is replaced, and is in place before
# a new server starts, so the server's own outbound check is a real one.
resource "aws_network_interface" "sensor" {
  subnet_id       = aws_subnet.sensor.id
  security_groups = [aws_security_group.sensor.id]
  tags            = { Name = "honeypot-sensor" }
}

resource "aws_eip" "sensor" {
  domain            = "vpc"
  network_interface = aws_network_interface.sensor.id
  depends_on        = [aws_internet_gateway.sensor]
}

resource "aws_instance" "sensor" {
  ami           = var.image_id
  instance_type = "t4g.micro"
  primary_network_interface {
    network_interface_id = aws_network_interface.sensor.id
  }
  # No metadata service and no role, so there are no AWS keys here to steal.
  metadata_options {
    http_endpoint = "disabled"
    http_tokens   = "required"
  }
  # "unlimited" would let an attacker run up the bill.
  credit_specification {
    cpu_credits = "standard"
  }
  root_block_device {
    volume_type           = "gp3"
    volume_size           = 8
    encrypted             = true
    delete_on_termination = true
  }
  # Captured data. It is erased with the server.
  ebs_block_device {
    device_name           = "/dev/sdf"
    volume_type           = "gp3"
    volume_size           = 8
    encrypted             = true
    delete_on_termination = true
  }
  # The network, both locks and the recorder must exist first.
  depends_on = [aws_eip.sensor, aws_network_acl.sensor, aws_route_table_association.sensor, aws_flow_log.sensor]
  tags       = { Name = "honeypot-sensor" }
}

# AWS's own record of all traffic. It goes to the monitoring account, so someone
# who breaks into this account can't delete what was already written.
resource "aws_flow_log" "sensor" {
  vpc_id                   = aws_vpc.sensor.id
  traffic_type             = "ALL"
  log_destination_type     = "s3"
  log_destination          = var.flow_log_bucket_arn
  max_aggregation_interval = 60
  # collector/honeypot_collector/flowlogs.py needs these fields.
  log_format = "$${start} $${end} $${srcaddr} $${dstaddr} $${srcport} $${dstport} $${protocol} $${tcp-flags} $${action} $${flow-direction} $${log-status}"
}

resource "aws_budgets_budget" "sensor" {
  name         = "honeypot-sensor"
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

output "sensor_host" {
  description = "SENSOR_HOST in the monitoring server's .env"
  value       = aws_eip.sensor.public_ip
}

output "flow_logs" {
  description = "FLOW_LOGS in the monitoring server's .env"
  value       = "s3://${trimprefix(var.flow_log_bucket_arn, "arn:aws:s3:::")}/AWSLogs/${data.aws_caller_identity.this.account_id}/vpcflowlogs/${var.region}/"
}

output "open_to_internet" {
  value = var.open_to_internet
}

output "instance_id" {
  value = aws_instance.sensor.id
}

output "region" {
  value = var.region
}

output "aws_profile" {
  value = var.aws_profile
}
