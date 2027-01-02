# These use a stand-in for AWS, so they need no account and cost nothing.
mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
}

variables {
  aws_profile          = "test"
  sensor_account_id    = "123456789012"
  admin_ssh_public_key = "ssh-ed25519 AAAA you"
  alert_email          = "you@example.com"
  vpn_devices = [
    { name = "laptop", public_key = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=" },
    { name = "phone", public_key = "BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBA=" },
  ]
}

run "only_the_vpn_is_open" {
  command = plan
  assert {
    condition     = [for r in aws_security_group.monitor.ingress : "${r.protocol} ${r.from_port}-${r.to_port}"] == ["udp 51820-51820"]
    error_message = "Only WireGuard may be reachable from outside."
  }
  assert {
    condition     = strcontains(local.user_data, "AllowedIPs = 10.99.0.3/32") && !strcontains(local.user_data, "AllowedIPs = 10.99.0.1/32")
    error_message = "Each device needs its own VPN address."
  }
  assert {
    condition     = aws_s3_bucket_public_access_block.flow_logs.restrict_public_buckets && aws_s3_bucket_public_access_block.flow_logs.block_public_policy
    error_message = "The traffic records must stay private."
  }
}
