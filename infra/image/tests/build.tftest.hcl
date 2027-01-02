# These use a stand-in for AWS, so they need no account and cost nothing.
mock_provider "aws" {}

variables {
  aws_profile          = "test"
  collector_public_key = "ssh-ed25519 AAAA collector"
  settings_dir         = "../../sensor"
}

run "fits_and_is_unreachable" {
  command = plan
  assert {
    condition     = length(local.user_data) * 3 / 4 < 16384
    error_message = "AWS accepts at most 16 KB of setup instructions."
  }
  assert {
    condition     = length(aws_security_group.build.ingress) == 0
    error_message = "Nobody may connect to the temporary server."
  }
}

run "refuses_a_key_with_options" {
  command = plan
  variables {
    collector_public_key = "command=\"/bin/sh\" ssh-ed25519 AAAA x"
  }
  expect_failures = [var.collector_public_key]
}
