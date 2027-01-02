# A temporary server that turns plain Ubuntu into the sensor image.
# infra/build-image.sh starts it, saves the image, then deletes everything here.

variable "collector_public_key" {
  description = "The line that setup.sh prints on the monitoring server. It lets the collector read logs."
  type        = string
  validation {
    condition     = can(regex("^ssh-ed25519 [A-Za-z0-9+/=]+( [A-Za-z0-9@._-]+)?$", var.collector_public_key))
    error_message = "This must be one line that starts with ssh-ed25519."
  }
}

variable "settings_dir" {
  description = "Your own hostname and fake logins, which git ignores. The public examples are easy to spot."
  type        = string
  default     = "../../sensor/local"
}

locals {
  repo = "${path.module}/../../sensor"
  files = merge(
    { for f in ["build", "start", "check-outbound", "sshd_config", "sensor.service", "ssh-key.conf", "network.yaml"] :
    "host/${f}" => file("${local.repo}/host/${f}") },
    {
      "compose.yaml"        = file("${local.repo}/compose.yaml")
      "read-log"            = file("${local.repo}/read-log")
      "local/cowrie.cfg"    = file("${var.settings_dir}/cowrie.cfg")
      "local/userdb.txt"    = file("${var.settings_dir}/userdb.txt")
      "host/logreader_keys" = "restrict ${trimspace(var.collector_public_key)}\n"
    }
  )
  user_data = base64gzip(join("\n", ["#cloud-config", yamlencode({
    write_files = [for path, text in local.files : { path = "/opt/sensor/${path}", encoding = "b64", content = base64encode(text) }]
    runcmd      = [["bash", "/opt/sensor/host/build"]]
  })]))
}

data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"] # Canonical, who make Ubuntu
  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-arm64-server-*"]
  }
}

resource "aws_vpc" "build" {
  cidr_block = "10.21.0.0/24"
}

resource "aws_internet_gateway" "build" {
  vpc_id = aws_vpc.build.id
}

resource "aws_subnet" "build" {
  vpc_id     = aws_vpc.build.id
  cidr_block = "10.21.0.0/26"
}

resource "aws_route_table" "build" {
  vpc_id = aws_vpc.build.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.build.id
  }
}

resource "aws_route_table_association" "build" {
  subnet_id      = aws_subnet.build.id
  route_table_id = aws_route_table.build.id
}

# It can download, but nobody can connect to it.
resource "aws_security_group" "build" {
  name        = "sensor-image-build"
  description = "Out only"
  vpc_id      = aws_vpc.build.id
  ingress     = []
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_instance" "build" {
  ami                                  = data.aws_ami.ubuntu.id
  instance_type                        = "t4g.small"
  subnet_id                            = aws_subnet.build.id
  vpc_security_group_ids               = [aws_security_group.build.id]
  associate_public_ip_address          = true
  user_data_base64                     = local.user_data
  instance_initiated_shutdown_behavior = "stop"
  metadata_options {
    http_tokens = "required"
  }
  credit_specification {
    cpu_credits = "standard"
  }
  root_block_device {
    volume_type = "gp3"
    volume_size = 8
    encrypted   = true
  }
  depends_on = [aws_route_table_association.build]
  tags       = { Name = "sensor-image-build" }
}

output "instance_id" {
  value = aws_instance.build.id
}

output "region" {
  value = var.region
}

output "aws_profile" {
  value = var.aws_profile
}
