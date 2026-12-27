terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

variable "enable_billable_resources" {
  type    = bool
  default = false
}

resource "aws_kinesis_stream" "readings" {
  count            = var.enable_billable_resources ? 1 : 0
  name             = "energystream-readings"
  shard_count      = 1
  encryption_type  = "KMS"
  kms_key_id       = "alias/aws/kinesis"
  retention_period = 24
}

resource "aws_sns_topic" "alerts" {
  count             = var.enable_billable_resources ? 1 : 0
  name              = "energystream-alerts"
  kms_master_key_id = "alias/aws/sns"
}

variable "lambda_arn" {
  type    = string
  default = ""
}

resource "aws_lambda_event_source_mapping" "readings" {
  count             = var.enable_billable_resources ? 1 : 0
  event_source_arn  = aws_kinesis_stream.readings[0].arn
  function_name     = var.lambda_arn
  starting_position = "LATEST"
  batch_size        = 100
  lifecycle {
    precondition {
      condition     = length(var.lambda_arn) > 0
      error_message = "Supply a separately managed Lambda ARN before enabling this profile."
    }
  }
}
