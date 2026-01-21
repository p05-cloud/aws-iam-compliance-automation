# IAM Compliance Rules Documentation

## Overview

This document describes the security compliance rules enforced by the IAM Access Compliance Automation system. These rules maintain a strong security posture across all monitored AWS accounts.

## Compliance Rules Summary

| Rule | Threshold | Action | Notification |
|------|-----------|--------|--------------|
| MFA Required | Console access + No MFA | Disable login | Email user |
| Inactivity | 50+ days no login | Disable login | Email user |
| New User Grace | 3+ days since creation, never logged in | Disable login | Email user |
| Key Age | 90+ days active key | Send reminder | Email user |

---

## Rule 1: MFA Requirement

### Description
All IAM users with console access must have MFA enabled.

### Rationale
Multi-Factor Authentication provides an additional layer of security beyond username and password, significantly reducing the risk of unauthorized access.

### Configuration
```hcl
enforce_mfa = true  # Set to false to disable
```

### Action Taken
- Console access disabled (login profile deleted)
- User notified via email

### Remediation
1. Contact support to re-enable access
2. Set up MFA device (virtual or hardware)
3. Verify MFA is working
4. Request access restoration

---

## Rule 2: Inactivity Threshold

### Description
Users who haven't logged in for a configurable number of days will have their console access disabled.

### Default Threshold
50 days

### Rationale
Inactive accounts represent a security risk:
- May belong to former employees
- Could be compromised without detection
- Increase attack surface

### Configuration
```hcl
enforce_inactivity = true
inactivity_threshold_days = 50
```

### Action Taken
- Console access disabled
- User notified via email

### Remediation
1. Contact support for access restoration
2. Provide business justification
3. Complete required security training (if applicable)

---

## Rule 3: New User Grace Period

### Description
Newly created IAM users must log in within a grace period.

### Default Grace Period
3 days

### Rationale
Accounts created but never used may indicate:
- Mistaken account creation
- User left before onboarding
- Potentially unauthorized account

### Configuration
```hcl
enforce_new_user = true
new_user_grace_days = 3
```

### Action Taken
- Console access disabled
- User notified via email

### Remediation
1. Contact support
2. Verify account was intended
3. Request access with manager approval

---

## Rule 4: Access Key Age Monitoring

### Description
Active access keys older than a threshold trigger rotation reminders.

### Default Threshold
90 days

### Rationale
Long-lived access keys increase risk of:
- Key exposure in code repositories
- Key compromise without detection
- Continued access after employee departure

### Configuration
```hcl
send_key_reminders = true
key_rotation_days = 90
```

### Action Taken
- Email reminder sent (keys NOT automatically disabled)

### Key Rotation Steps
1. Create new access key in AWS console
2. Update applications with new key
3. Test applications thoroughly
4. Disable (don't delete) old key
5. After verification, delete old key

---

## IAM User Tag Requirements

### Required Tags

| Tag Key | Purpose | Required for Enforcement |
|---------|---------|-------------------------|
| `Name` | Display name in notifications | Yes |
| `OwnerEmail` | Email for notifications | Yes |

### Important
Users **without** the `OwnerEmail` tag are **skipped** for enforcement to prevent silent lockouts.

### Adding Tags

**AWS Console:**
1. IAM → Users → Select user
2. Tags tab → Add tags

**AWS CLI:**
```bash
aws iam tag-user \
  --user-name johndoe \
  --tags \
    Key=Name,Value="John Doe" \
    Key=OwnerEmail,Value="john.doe@example.com"
```

**Terraform:**
```hcl
resource "aws_iam_user" "example" {
  name = "johndoe"
  
  tags = {
    Name       = "John Doe"
    OwnerEmail = "john.doe@example.com"
  }
}
```

---

## Dry Run Mode

Test enforcement without making changes:

```hcl
dry_run = true
```

In dry-run mode:
- All checks performed
- Reports generated
- **No accounts disabled**
- Logs show what *would* happen

Always test with `dry_run = true` before enabling enforcement.

---

## Exemptions

### Service Accounts
Service accounts typically don't need console access or MFA. Ensure they:
- Don't have login profiles
- Use access keys only when necessary
- Have keys rotated regularly

### Break-Glass Accounts
Emergency access accounts may need different thresholds:
- Consider longer inactivity thresholds
- Document in security exceptions
- Review regularly

### Requesting Exemptions
1. Submit security exception request
2. Document business justification
3. Specify which rules need exemption
4. Define review period

---

## Email Templates

### Account Disabled Notice
```
Subject: AWS IAM Access Revoked - {username}

Dear {username},

Your AWS console access has been revoked due to:
{reason}

This action is per organizational security policies.
Contact {support_email} for assistance.

Regards,
{organization_name}
```

### Access Key Rotation Reminder
```
Subject: AWS Access Key Rotation Required - {username}

Dear {username},

Your AWS Access Key (ID: {key_id}) in {account_name} 
is {key_age} days old.

Access keys should be rotated every {threshold} days.

If not rotated within 7 days, the key may be 
deactivated automatically.

Contact {support_email} for assistance.
```

---

## Monitoring & Logging

### CloudWatch Metrics
- Lambda invocations
- Lambda errors
- Execution duration

### Log Analysis
Review logs for:
- Users checked
- Actions taken
- Errors encountered
- Emails sent

### Recommended Alarms
1. Lambda Errors > 0
2. High disable count in single run
3. Email delivery failures

---

## Contact

For questions about compliance rules:
- Security Team: security@example.com
- Support: support@example.com
