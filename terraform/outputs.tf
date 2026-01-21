# =============================================================================
# AWS IAM Compliance Automation - Terraform Outputs
# =============================================================================

output "lambda_function_arn" {
  description = "ARN of the IAM compliance Lambda function"
  value       = aws_lambda_function.compliance.arn
}

output "lambda_function_name" {
  description = "Name of the IAM compliance Lambda function"
  value       = aws_lambda_function.compliance.function_name
}

output "lambda_role_arn" {
  description = "ARN of the Lambda execution role"
  value       = aws_iam_role.lambda.arn
}

output "lambda_role_name" {
  description = "Name of the Lambda execution role"
  value       = aws_iam_role.lambda.name
}

output "report_bucket_name" {
  description = "Name of the S3 bucket for reports"
  value       = local.bucket_name
}

output "schedule_rule_arn" {
  description = "ARN of the EventBridge schedule rule"
  value       = aws_cloudwatch_event_rule.schedule.arn
}

output "cross_account_roles_needed" {
  description = "Cross-account roles that must exist in target accounts"
  value = {
    for name, config in var.target_accounts :
    name => config != null ? "arn:aws:iam::${config.account_id}:role/${config.role_name}" : "Local account (no role needed)"
  }
}

output "deployment_summary" {
  description = "Summary of the deployment configuration"
  value = {
    function_name       = aws_lambda_function.compliance.function_name
    schedule            = var.schedule_expression
    schedule_enabled    = var.schedule_enabled
    target_accounts     = keys(var.target_accounts)
    report_bucket       = local.bucket_name
    dry_run_mode        = var.dry_run
    compliance_rules = {
      mfa_required         = var.enforce_mfa
      inactivity_days      = var.inactivity_threshold_days
      new_user_grace_days  = var.new_user_grace_days
      key_rotation_days    = var.key_rotation_days
    }
  }
}
