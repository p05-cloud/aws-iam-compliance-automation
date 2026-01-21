# =============================================================================
# Cross-Account IAM Role for Compliance Automation
# =============================================================================
# Deploy this module in each target AWS account to allow the central Lambda
# function to check IAM compliance and enforce policies.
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
  }
}

data "aws_caller_identity" "current" {}

# -----------------------------------------------------------------------------
# Variables
# -----------------------------------------------------------------------------

variable "role_name" {
  description = "Name of the IAM role to create"
  type        = string
  default     = "IAMComplianceRole"
}

variable "central_account_id" {
  description = "AWS Account ID where the central Lambda function is deployed"
  type        = string
}

variable "central_lambda_role_name" {
  description = "Name of the Lambda execution role in the central account"
  type        = string
  default     = "iam-compliance-lambda-role"
}

variable "allow_enforcement" {
  description = "Allow the role to disable user login profiles (set false for read-only)"
  type        = bool
  default     = true
}

variable "common_tags" {
  description = "Common tags"
  type        = map(string)
  default = {
    Project   = "IAM-Compliance-Automation"
    ManagedBy = "Terraform"
  }
}

# -----------------------------------------------------------------------------
# IAM Role
# -----------------------------------------------------------------------------

resource "aws_iam_role" "compliance" {
  name        = var.role_name
  description = "Allows cross-account access for IAM compliance automation"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Principal = {
          AWS = "arn:aws:iam::${var.central_account_id}:role/${var.central_lambda_role_name}"
        }
        Action = "sts:AssumeRole"
      }
    ]
  })

  tags = merge(var.common_tags, {
    Name    = var.role_name
    Purpose = "IAM Compliance Cross-Account Access"
  })
}

# Read-Only IAM Policy
resource "aws_iam_role_policy" "iam_read" {
  name = "${var.role_name}-iam-read"
  role = aws_iam_role.compliance.id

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

# Enforcement Policy (Optional)
resource "aws_iam_role_policy" "iam_enforce" {
  count = var.allow_enforcement ? 1 : 0
  name  = "${var.role_name}-iam-enforce"
  role  = aws_iam_role.compliance.id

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

# -----------------------------------------------------------------------------
# Outputs
# -----------------------------------------------------------------------------

output "role_arn" {
  description = "ARN of the cross-account IAM role"
  value       = aws_iam_role.compliance.arn
}

output "role_name" {
  description = "Name of the cross-account IAM role"
  value       = aws_iam_role.compliance.name
}

output "account_id" {
  description = "AWS Account ID where the role was created"
  value       = data.aws_caller_identity.current.account_id
}

output "configuration_snippet" {
  description = "Configuration snippet for the central account terraform.tfvars"
  value       = <<-EOT
    # Add this to your target_accounts in terraform.tfvars:
    "${data.aws_caller_identity.current.account_id}" = {
      account_id = "${data.aws_caller_identity.current.account_id}"
      role_name  = "${aws_iam_role.compliance.name}"
    }
  EOT
}
