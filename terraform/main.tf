# =============================================================================
# AWS IAM Compliance Automation - Main Terraform Configuration
# =============================================================================
# Automated IAM user compliance enforcement and reporting across AWS accounts.
#
# Features:
# - MFA enforcement
# - Inactivity monitoring (configurable threshold)
# - New user compliance (configurable grace period)
# - Access key age monitoring
# - Cross-account management via STS AssumeRole
# - Excel report generation
# - Email notifications via SES/SMTP
#
# Author: Pushpak Patil - Cloud Automation
# =============================================================================

terraform {
  required_version = ">= 1.0.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.0.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = ">= 2.0.0"
    }
    null = {
      source  = "hashicorp/null"
      version = ">= 3.0.0"
    }
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = var.common_tags
  }
}

# =============================================================================
# Data Sources
# =============================================================================

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

# =============================================================================
# Local Values
# =============================================================================

locals {
  name_prefix          = var.project_name
  target_accounts_json = jsonencode(var.target_accounts)
  email_recipients     = join(",", var.email_recipients)
}

# =============================================================================
# S3 Bucket for Reports
# =============================================================================

resource "aws_s3_bucket" "reports" {
  count  = var.create_report_bucket ? 1 : 0
  bucket = var.report_bucket_name

  tags = {
    Name = var.report_bucket_name
  }
}

resource "aws_s3_bucket_versioning" "reports" {
  count  = var.create_report_bucket ? 1 : 0
  bucket = aws_s3_bucket.reports[0].id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "reports" {
  count  = var.create_report_bucket ? 1 : 0
  bucket = aws_s3_bucket.reports[0].id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "reports" {
  count  = var.create_report_bucket ? 1 : 0
  bucket = aws_s3_bucket.reports[0].id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "reports" {
  count  = var.create_report_bucket ? 1 : 0
  bucket = aws_s3_bucket.reports[0].id

  rule {
    id     = "expire-old-reports"
    status = "Enabled"

    filter {
      prefix = var.report_folder
    }

    expiration {
      days = var.report_retention_days
    }
  }
}

data "aws_s3_bucket" "existing" {
  count  = var.create_report_bucket ? 0 : 1
  bucket = var.report_bucket_name
}

locals {
  bucket_name = var.create_report_bucket ? aws_s3_bucket.reports[0].bucket : data.aws_s3_bucket.existing[0].bucket
  bucket_arn  = var.create_report_bucket ? aws_s3_bucket.reports[0].arn : data.aws_s3_bucket.existing[0].arn
}

# =============================================================================
# Lambda Layer (openpyxl, pytz)
# =============================================================================

resource "null_resource" "lambda_layer" {
  triggers = {
    requirements = filemd5("${var.lambda_source_path}/requirements.txt")
  }

  provisioner "local-exec" {
    command = <<-EOT
      rm -rf ${path.module}/layer
      mkdir -p ${path.module}/layer/python
      pip install -r ${var.lambda_source_path}/requirements.txt -t ${path.module}/layer/python --quiet
      cd ${path.module}/layer && zip -r ../lambda-layer.zip python
    EOT
  }
}

resource "aws_lambda_layer_version" "dependencies" {
  filename            = "${path.module}/lambda-layer.zip"
  layer_name          = "${local.name_prefix}-dependencies"
  compatible_runtimes = ["python3.11", "python3.12"]
  description         = "openpyxl and pytz for IAM compliance automation"

  depends_on = [null_resource.lambda_layer]
}

# =============================================================================
# IAM Role for Lambda
# =============================================================================

resource "aws_iam_role" "lambda" {
  name = "${local.name_prefix}-lambda-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
        Action = "sts:AssumeRole"
      }
    ]
  })
}

# CloudWatch Logs Policy
resource "aws_iam_role_policy" "logs" {
  name = "${local.name_prefix}-logs"
  role = aws_iam_role.lambda.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = "arn:aws:logs:${data.aws_region.current.name}:${data.aws_caller_identity.current.account_id}:log-group:/aws/lambda/${local.name_prefix}*:*"
      }
    ]
  })
}

# IAM Policy - Read Operations
resource "aws_iam_role_policy" "iam_read" {
  name = "${local.name_prefix}-iam-read"
  role = aws_iam_role.lambda.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "IAMReadOnly"
        Effect = "Allow"
        Action = [
          "iam:ListUsers",
          "iam:GetUser",
          "iam:GetLoginProfile",
          "iam:ListMFADevices",
          "iam:ListAccessKeys",
          "iam:GetAccessKeyLastUsed",
          "iam:ListUserTags"
        ]
        Resource = "*"
      }
    ]
  })
}

# IAM Policy - Enforcement (delete login profile)
resource "aws_iam_role_policy" "iam_enforce" {
  name = "${local.name_prefix}-iam-enforce"
  role = aws_iam_role.lambda.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "IAMEnforcement"
        Effect = "Allow"
        Action = [
          "iam:DeleteLoginProfile"
        ]
        Resource = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:user/*"
      }
    ]
  })
}

# S3 Policy
resource "aws_iam_role_policy" "s3" {
  name = "${local.name_prefix}-s3"
  role = aws_iam_role.lambda.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:PutObject",
          "s3:GetObject"
        ]
        Resource = "${local.bucket_arn}/${var.report_folder}/*"
      }
    ]
  })
}

# Secrets Manager Policy
resource "aws_iam_role_policy" "secrets" {
  count = var.smtp_secret_arn != "" ? 1 : 0
  name  = "${local.name_prefix}-secrets"
  role  = aws_iam_role.lambda.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = "secretsmanager:GetSecretValue"
        Resource = var.smtp_secret_arn
      }
    ]
  })
}

# Cross-Account STS Policy
resource "aws_iam_role_policy" "cross_account" {
  count = length([for k, v in var.target_accounts : v if v != null]) > 0 ? 1 : 0
  name  = "${local.name_prefix}-cross-account"
  role  = aws_iam_role.lambda.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = "sts:AssumeRole"
        Resource = [
          for name, config in var.target_accounts :
          "arn:aws:iam::${config.account_id}:role/${config.role_name}"
          if config != null
        ]
      }
    ]
  })
}

# =============================================================================
# CloudWatch Log Group
# =============================================================================

resource "aws_cloudwatch_log_group" "lambda" {
  name              = "/aws/lambda/${local.name_prefix}"
  retention_in_days = var.log_retention_days
}

# =============================================================================
# Lambda Function
# =============================================================================

data "archive_file" "lambda" {
  type        = "zip"
  source_dir  = var.lambda_source_path
  output_path = "${path.module}/lambda.zip"
}

resource "aws_lambda_function" "compliance" {
  function_name    = local.name_prefix
  description      = "IAM compliance enforcement and reporting across AWS accounts"
  filename         = data.archive_file.lambda.output_path
  source_code_hash = data.archive_file.lambda.output_base64sha256
  handler          = "handler.lambda_handler"
  runtime          = var.lambda_runtime
  timeout          = var.lambda_timeout
  memory_size      = var.lambda_memory_size
  role             = aws_iam_role.lambda.arn

  layers = [aws_lambda_layer_version.dependencies.arn]

  environment {
    variables = {
      REPORT_BUCKET             = local.bucket_name
      REPORT_FOLDER             = var.report_folder
      SMTP_SECRET_NAME          = var.smtp_secret_name
      SMTP_ENDPOINT             = var.smtp_endpoint
      SMTP_PORT                 = tostring(var.smtp_port)
      EMAIL_SENDER              = var.email_sender
      EMAIL_RECIPIENTS          = local.email_recipients
      ORGANIZATION_NAME         = var.organization_name
      SUPPORT_EMAIL             = var.support_email
      TARGET_ACCOUNTS           = local.target_accounts_json
      INACTIVITY_THRESHOLD_DAYS = tostring(var.inactivity_threshold_days)
      NEW_USER_GRACE_DAYS       = tostring(var.new_user_grace_days)
      KEY_ROTATION_DAYS         = tostring(var.key_rotation_days)
      ENFORCE_MFA               = tostring(var.enforce_mfa)
      ENFORCE_INACTIVITY        = tostring(var.enforce_inactivity)
      ENFORCE_NEW_USER          = tostring(var.enforce_new_user)
      SEND_KEY_REMINDERS        = tostring(var.send_key_reminders)
      DRY_RUN                   = tostring(var.dry_run)
    }
  }

  depends_on = [
    aws_iam_role_policy.logs,
    aws_cloudwatch_log_group.lambda
  ]
}

# =============================================================================
# EventBridge Schedule
# =============================================================================

resource "aws_cloudwatch_event_rule" "schedule" {
  name                = "${local.name_prefix}-schedule"
  description         = "Triggers IAM compliance check"
  schedule_expression = var.schedule_expression
  state               = var.schedule_enabled ? "ENABLED" : "DISABLED"
}

resource "aws_cloudwatch_event_target" "lambda" {
  rule      = aws_cloudwatch_event_rule.schedule.name
  target_id = "TriggerLambda"
  arn       = aws_lambda_function.compliance.arn
}

resource "aws_lambda_permission" "eventbridge" {
  statement_id  = "AllowEventBridge"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.compliance.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.schedule.arn
}

# =============================================================================
# CloudWatch Alarms (Optional)
# =============================================================================

resource "aws_cloudwatch_metric_alarm" "errors" {
  count               = var.create_alarms ? 1 : 0
  alarm_name          = "${local.name_prefix}-errors"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "Errors"
  namespace           = "AWS/Lambda"
  period              = 300
  statistic           = "Sum"
  threshold           = 0
  alarm_description   = "IAM Compliance Lambda function errors"
  treat_missing_data  = "notBreaching"

  dimensions = {
    FunctionName = aws_lambda_function.compliance.function_name
  }
}
