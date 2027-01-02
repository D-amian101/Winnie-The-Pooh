# These fail if a change would let the sensor out, or open it by accident.
# They use a stand-in for AWS, so they need no account and cost nothing.
mock_provider "aws" {}

variables {
  aws_profile         = "test"
  image_id            = "ami-00000000000000000"
  monitor_ip          = "192.0.2.10"
  flow_log_bucket_arn = "arn:aws:s3:::example"
  alert_email         = "you@example.com"
}

run "closed_by_default" {
  command = plan
  assert {
    condition     = [for r in aws_security_group.sensor.ingress : "${r.from_port}-${r.to_port} ${join(",", r.cidr_blocks)}"] == ["52022-52022 192.0.2.10/32"]
    error_message = "Until you open it, only the collector may reach the sensor."
  }
  assert {
    condition     = length(aws_network_acl.sensor.ingress) == 1
    error_message = "The second lock must be closed too."
  }
}

run "nothing_gets_out" {
  command = plan
  variables {
    open_to_internet = true
  }
  assert {
    condition     = length(aws_security_group.sensor.egress) == 0
    error_message = "The sensor must have no outbound rules."
  }
  assert {
    condition     = alltrue([for r in aws_network_acl.sensor.egress : r.protocol == "6" && r.from_port >= 1024])
    error_message = "The second lock may only let out answers to visitors."
  }
  assert {
    condition     = toset([for r in aws_security_group.sensor.ingress : r.from_port if contains(r.cidr_blocks, "0.0.0.0/0")]) == toset([22, 23])
    error_message = "Only the two fake services may be public."
  }
  assert {
    condition     = aws_vpc.sensor.enable_dns_support == false
    error_message = "Amazon DNS must be off. Firewall rules can't block it."
  }
  assert {
    condition     = aws_instance.sensor.metadata_options[0].http_endpoint == "disabled" && !strcontains(file("main.tf"), "iam_instance_profile")
    error_message = "The sensor must not hold any AWS keys."
  }
  assert {
    condition     = aws_instance.sensor.credit_specification[0].cpu_credits == "standard"
    error_message = "Attackers must not be able to run up the bill."
  }
  assert {
    condition     = aws_flow_log.sensor.traffic_type == "ALL" && alltrue([for f in ["end", "srcport", "protocol", "tcp-flags", "action", "flow-direction", "log-status"] : strcontains(aws_flow_log.sensor.log_format, "$${${f}}")])
    error_message = "flowlogs.py needs these fields for all traffic."
  }
}

run "refuses_a_wide_collector_address" {
  command = plan
  variables {
    monitor_ip = "0.0.0.0/0"
  }
  expect_failures = [var.monitor_ip]
}
