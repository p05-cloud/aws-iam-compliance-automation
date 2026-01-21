# AWS IAM Access Compliance Automation

This automation centralizes IAM security enforcement across all your AWS accounts - enforcing MFA, monitoring activity, and generating comprehensive compliance reports automatically! 🔐

[![Terraform](https://img.shields.io/badge/Terraform-%3E%3D1.0-623CE4?logo=terraform)](https://www.terraform.io/)
[![CloudFormation](https://img.shields.io/badge/CloudFormation-AWS-FF9900?logo=amazon-aws)](https://aws.amazon.com/cloudformation/)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Automated IAM user compliance enforcement and reporting across multiple AWS accounts. Enforces security policies like MFA requirements, monitors user activity patterns, and generates comprehensive Excel reports.

## 🌟 Features

| Feature | Description |
|---------|-------------|
| **MFA Enforcement** | Automatically disables console access for users without MFA |
| **Inactivity Monitoring** | Disables users inactive for 50+ days (configurable) |
| **New User Compliance** | Disables accounts unused within 3 days of creation (configurable) |
| **Access Key Monitoring** | Sends rotation reminders for keys older than 90 days (configurable) |
| **Cross-Account Management** | Monitors multiple AWS accounts via STS AssumeRole |
| **Excel Reports** | Generates formatted workbooks with separate sheets per account |
| **Email Notifications** | Notifies users when actions are taken + distributes reports |
| **Dry-Run Mode** | Test changes before enforcement |
| **Dual IaC Support** | Both Terraform and CloudFormation templates |

## 📐 Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              CENTRAL ACCOUNT                                 │
│                                                                              │
│  ┌─────────────────┐         ┌─────────────────────────────────────────┐   │
│  │   EventBridge   │────────▶│      IAM Compliance Lambda              │   │
│  │   (Daily/Weekly)│         │                                         │   │
│  └─────────────────┘         │  1. Check MFA compliance                │   │
│                              │  2. Check user activity                 │   │
│                              │  3. Check access key age                │   │
│                              │  4. Enforce policies (disable access)   │   │
│                              │  5. Generate Excel report               │   │
│                              │  6. Send email notifications            │   │
│                              └────────────────┬────────────────────────┘   │
│                                               │                             │
│          ┌────────────────────────────────────┼────────────────────┐       │
│          ▼                                    ▼                    ▼       │
│  ┌───────────────┐                   ┌───────────────┐    ┌──────────────┐│
│  │  S3 Bucket    │                   │    SES/SMTP   │    │   Secrets    ││
│  │  (Reports)    │                   │   (Email)     │    │   Manager    ││
│  └───────────────┘                   └───────────────┘    └──────────────┘│
└─────────────────────────────────────────────────────────────────────────────┘
                                        │
                                        │ STS AssumeRole
                                        ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                              TARGET ACCOUNTS                                 │
│  ┌─────────────────────┐  ┌─────────────────────┐  ┌─────────────────────┐ │
│  │   Security (Local)  │  │    Production       │  │    Development      │ │
│  │                     │  │  ┌───────────────┐  │  │  ┌───────────────┐  │ │
│  │  IAM Users ──────┐  │  │  │ IAM Role      │  │  │  │ IAM Role      │  │ │
│  │                  │  │  │  │ (Cross-Acct)  │  │  │  │ (Cross-Acct)  │  │ │
│  │  Check & Enforce │  │  │  └───────────────┘  │  │  └───────────────┘  │ │
│  └─────────────────────┘  └─────────────────────┘  └─────────────────────┘ │
└─────────────────────────────────────────────────────────────────────────────┘
```

## 🚀 Quick Start

### Option 1: Terraform Deployment

```bash
# Clone the repository
git clone https://github.com/p05-cloud/aws-iam-compliance-automation.git
cd aws-iam-compliance-automation/terraform

# Configure variables
cp terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars with your configuration

# Deploy
terraform init
terraform plan
terraform apply
```

### Option 2: CloudFormation Deployment

```bash
# Package Lambda code
cd lambda/src
zip -r iam-compliance.zip .

# Upload to S3
aws s3 cp iam-compliance.zip s3://your-bucket/lambda-code/

# Create Lambda layer
pip install openpyxl pytz -t python/
zip -r layer.zip python
aws lambda publish-layer-version \
  --layer-name iam-compliance-deps \
  --zip-file fileb://layer.zip \
  --compatible-runtimes python3.11

# Deploy CloudFormation stack
aws cloudformation deploy \
  --template-file cloudformation/main.yaml \
  --stack-name iam-compliance-automation \
  --parameter-overrides \
    ReportBucketName=my-report-bucket \
    LambdaCodeBucket=your-bucket \
    LambdaLayerArn=arn:aws:lambda:us-east-1:123456789012:layer:iam-compliance-deps:1 \
  --capabilities CAPABILITY_NAMED_IAM
```

## ⚙️ Configuration

### Target Accounts

```hcl
# terraform.tfvars
target_accounts = {
  # Local account - no cross-account role needed
  "Security" = null
  
  # Cross-account access
  "Production" = {
    account_id = "123456789012"
    role_name  = "IAMComplianceRole"
  }
  "DevQA" = {
    account_id = "210987654321"
    role_name  = "IAMComplianceRole"
  }
}
```

### Compliance Rules

| Rule | Default | Description |
|------|---------|-------------|
| MFA Required | Enabled | Disable users without MFA |
| Inactivity Threshold | 50 days | Disable inactive users |
| New User Grace Period | 3 days | Time for new users to log in |
| Key Rotation Reminder | 90 days | Send reminders for old keys |

### Feature Flags

```hcl
# Enable/disable specific enforcement actions
enforce_mfa        = true   # Disable users without MFA
enforce_inactivity = true   # Disable inactive users  
enforce_new_user   = true   # Disable new users who don't log in
send_key_reminders = true   # Send access key rotation reminders

# SAFETY: Test without making changes
dry_run = true
```

## 📊 Report Output

Each Excel report includes separate sheets per account with:

| Column | Description |
|--------|-------------|
| Username | IAM username |
| Name | Display name (from tag) |
| OwnerEmail | Contact email (from tag) |
| Last Activity | Last console login |
| MFA Status | Enabled/Disabled |
| Access Key Enabled | Yes/No/No Keys |
| Access Key Age | Days since creation |
| Access Key Last Used | Last API call date |
| Console Access | Enabled/Disabled |
| Password Age | Days since password set |

## 🏷️ IAM User Tag Requirements

For notifications to work, IAM users **must** have these tags:

| Tag Key | Description | Required |
|---------|-------------|----------|
| `Name` | User's display name | Yes |
| `OwnerEmail` | Email for notifications | Yes |

**Important**: Users without `OwnerEmail` tag will be **skipped** for enforcement.

```bash
# Add tags via AWS CLI
aws iam tag-user \
  --user-name johndoe \
  --tags Key=Name,Value="John Doe" Key=OwnerEmail,Value="john@example.com"
```

## 🔐 Cross-Account Setup

Deploy the cross-account role in each target account:

### Terraform

```bash
cd terraform/modules/cross-account-role

terraform apply \
  -var="central_account_id=YOUR_CENTRAL_ACCOUNT_ID" \
  -var="central_lambda_role_name=iam-compliance-lambda-role"
```

### CloudFormation

```bash
aws cloudformation deploy \
  --template-file cloudformation/cross-account-role.yaml \
  --stack-name iam-compliance-role \
  --parameter-overrides \
    CentralAccountId=YOUR_CENTRAL_ACCOUNT_ID \
    CentralLambdaRoleName=iam-compliance-lambda-role \
  --capabilities CAPABILITY_NAMED_IAM
```

## 📁 Project Structure

```
aws-iam-compliance-automation/
├── README.md
├── LICENSE
├── .gitignore
├── .github/
│   └── workflows/
│       └── validate.yml          # CI/CD pipeline
├── terraform/
│   ├── main.tf                   # Main configuration
│   ├── variables.tf              # Input variables
│   ├── outputs.tf                # Outputs
│   ├── terraform.tfvars.example  # Example config
│   └── modules/
│       └── cross-account-role/   # Deploy in target accounts
│           └── main.tf
├── cloudformation/
│   ├── main.yaml                 # Main stack
│   └── cross-account-role.yaml   # Target account role
├── lambda/
│   └── src/
│       ├── handler.py            # Lambda function
│       └── requirements.txt      # Dependencies
└── docs/
    └── compliance-rules.md       # Detailed rule documentation
```

## 📧 Email Notifications

### User Disabled Notification
Sent when a user's console access is revoked:
- Reason for disablement
- Support contact information
- Account-specific context

### Access Key Rotation Reminder
Sent for keys older than threshold:
- Key ID and age
- Rotation instructions
- 7-day warning before potential deactivation

### Weekly Report
Distributed to configured recipients:
- Complete IAM inventory
- Compliance status per account
- Excel attachment

## 💰 Cost Estimation

| Component | Monthly Cost |
|-----------|--------------|
| Lambda (daily execution) | $1-5 |
| S3 (report storage) | $0.50 |
| CloudWatch Logs | $1-3 |
| SES (emails) | $0.10 per 1000 |
| **Total** | **~$5-10/month** |

## 🐛 Troubleshooting

### Users Not Being Disabled
1. Check if users have `OwnerEmail` tag (required)
2. Verify `dry_run` is set to `false`
3. Check CloudWatch logs for errors

### Cross-Account Access Denied
1. Verify cross-account role exists in target accounts
2. Check trust relationship includes correct Lambda role ARN
3. Ensure role name matches configuration

### Reports Not Generating
1. Verify S3 bucket exists and Lambda has write access
2. Check Lambda timeout (increase if many users)
3. Review CloudWatch logs for exceptions

## 🔒 Security Compliance Rules

| Rule | Trigger | Action |
|------|---------|--------|
| MFA Required | Console access + No MFA | Disable login profile |
| Inactivity | No login > threshold days | Disable login profile |
| New User | Created > grace period + Never logged in | Disable login profile |
| Key Age | Active key > threshold days | Send reminder email |

## 🤝 Contributing

Contributions are welcome! Please open an issue or submit a pull request.

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

---

**Maintained by [Pushpak Patil](https://github.com/p05-cloud) – Cloud Automation**

📧 Contact: pushpakpatil.cloud@gmail.com

*This automation enforces IAM security policies and saves hours of manual compliance work across multiple AWS accounts.*
