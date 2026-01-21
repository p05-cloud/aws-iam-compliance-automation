# =============================================================================
# AWS IAM Compliance Automation - Terraform Variables
# =============================================================================

# -----------------------------------------------------------------------------
# General Configuration
# -----------------------------------------------------------------------------

variable "aws_region" {
  description = "AWS region for deploying resources"
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Project name used for resource naming"
  type        = string
  default     = "iam-compliance"
}

variable "common_tags" {
  description = "Common tags to apply to all resources"
  type        = map(string)
  default = {
    Project     = "IAM-Compliance-Automation"
    ManagedBy   = "Terraform"
    Environment = "production"
  }
}

# -----------------------------------------------------------------------------
# S3 Configuration
# -----------------------------------------------------------------------------

variable "report_bucket_name" {
  description = "S3 bucket name for storing reports"
  type        = string
}

variable "create_report_bucket" {
  description = "Whether to create the S3 bucket (false if bucket already exists)"
  type        = bool
  default     = true
}

variable "report_folder" {
  description = "S3 folder prefix for reports"
  type        = string
  default     = "IAM_Reports"
}

variable "report_retention_days" {
  description = "Number of days to retain reports in S3"
  type        = number
  default     = 365
}

# -----------------------------------------------------------------------------
# Lambda Configuration
# -----------------------------------------------------------------------------

variable "lambda_source_path" {
  description = "Path to Lambda source code directory"
  type        = string
  default     = "../lambda/src"
}

variable "lambda_runtime" {
  description = "Lambda runtime"
  type        = string
  default     = "python3.11"
}

variable "lambda_timeout" {
  description = "Lambda timeout in seconds"
  type        = number
  default     = 300
}

variable "lambda_memory_size" {
  description = "Lambda memory size in MB"
  type        = number
  default     = 256
}

variable "log_retention_days" {
  description = "CloudWatch log retention in days"
  type        = number
  default     = 30
}

# -----------------------------------------------------------------------------
# Cross-Account Configuration
# -----------------------------------------------------------------------------

variable "target_accounts" {
  description = <<-EOT
    Map of target accounts for compliance monitoring.
    Set value to null for local account (no cross-account role needed).
    
    Example:
    {
      "Security" = null  # Local account
      "Production" = {
        account_id = "123456789012"
        role_name  = "IAMComplianceRole"
      }
    }
  EOT
  type = map(object({
    account_id = string
    role_name  = string
  }))
}

# -----------------------------------------------------------------------------
# Compliance Thresholds
# -----------------------------------------------------------------------------

variable "inactivity_threshold_days" {
  description = "Number of days of inactivity before disabling user"
  type        = number
  default     = 50
}

variable "new_user_grace_days" {
  description = "Number of days new users have to log in before being disabled"
  type        = number
  default     = 3
}

variable "key_rotation_days" {
  description = "Number of days after which access key rotation reminders are sent"
  type        = number
  default     = 90
}

# -----------------------------------------------------------------------------
# Compliance Feature Flags
# -----------------------------------------------------------------------------

variable "enforce_mfa" {
  description = "Disable users without MFA"
  type        = bool
  default     = true
}

variable "enforce_inactivity" {
  description = "Disable users who exceed inactivity threshold"
  type        = bool
  default     = true
}

variable "enforce_new_user" {
  description = "Disable new users who don't log in within grace period"
  type        = bool
  default     = true
}

variable "send_key_reminders" {
  description = "Send email reminders for old access keys"
  type        = bool
  default     = true
}

variable "dry_run" {
  description = "Run in dry-run mode (no enforcement actions taken)"
  type        = bool
  default     = false
}

# -----------------------------------------------------------------------------
# Email / SMTP Configuration
# -----------------------------------------------------------------------------

variable "smtp_secret_name" {
  description = "Secrets Manager secret name containing SMTP credentials (keys: smtp_username, smtp_password)"
  type        = string
  default     = ""
}

variable "smtp_secret_arn" {
  description = "ARN of the Secrets Manager secret (for IAM policy)"
  type        = string
  default     = ""
}

variable "smtp_endpoint" {
  description = "SMTP endpoint URL"
  type        = string
  default     = "email-smtp.us-east-1.amazonaws.com"
}

variable "smtp_port" {
  description = "SMTP port"
  type        = number
  default     = 587
}

variable "email_sender" {
  description = "Email sender address (must be verified in SES)"
  type        = string
  default     = ""
}

variable "email_recipients" {
  description = "List of email recipient addresses for reports"
  type        = list(string)
  default     = []
}

variable "organization_name" {
  description = "Organization name for email signatures"
  type        = string
  default     = "Cloud Team"
}

variable "support_email" {
  description = "Support email address for user notifications"
  type        = string
  default     = "support@example.com"
}

# -----------------------------------------------------------------------------
# Schedule Configuration
# -----------------------------------------------------------------------------

variable "schedule_expression" {
  description = "EventBridge schedule expression (cron or rate)"
  type        = string
  default     = "cron(0 6 * * ? *)" # Daily at 6 AM UTC
}

variable "schedule_enabled" {
  description = "Enable the scheduled trigger"
  type        = bool
  default     = true
}

# -----------------------------------------------------------------------------
# Monitoring
# -----------------------------------------------------------------------------

variable "create_alarms" {
  description = "Create CloudWatch alarms for Lambda errors"
  type        = bool
  default     = true
}
