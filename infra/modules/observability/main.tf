# observability: AWS watching Sentinel, so you still hear about it if Sentinel itself dies.
#
#   Always (free or close to it): the log group and two metric filters.
#   When alarms_enabled: the SNS topic with your email, and three alarms.
#
# (The AWS Budget is the fourth alarm in the outline. It lives in infra/bootstrap so it exists
#  before anything else does: budget first.)

data "aws_region" "current" {}
data "aws_partition" "current" {}

locals {
  metric_namespace = "Sentinel"
}

# Every log line ends up here: container output (via Docker's awslogs driver) and incidents.log
# (via the CloudWatch agent). 7 days is enough for a demo and keeps the storage cost near zero.
resource "aws_cloudwatch_log_group" "app" {
  name              = var.log_group_name
  retention_in_days = var.log_retention_days
}

# Sentinel prints "... Incident opened." in its alert line when an outage starts.
# Each such line adds 1 to the Sentinel/IncidentsOpened metric.
resource "aws_cloudwatch_log_metric_filter" "incidents_opened" {
  name           = "sentinel-incidents-opened"
  log_group_name = aws_cloudwatch_log_group.app.name
  pattern        = "\"Incident opened\""

  metric_transformation {
    name      = "IncidentsOpened"
    namespace = local.metric_namespace
    value     = "1"
    unit      = "Count"
  }
}

# Sentinel prints "heartbeat ok services=..." after every round of checks.
resource "aws_cloudwatch_log_metric_filter" "heartbeat" {
  name           = "sentinel-heartbeat"
  log_group_name = aws_cloudwatch_log_group.app.name
  pattern        = "\"heartbeat ok\""

  metric_transformation {
    name      = "Heartbeat"
    namespace = local.metric_namespace
    value     = "1"
    unit      = "Count"
  }
}

# ---------------------------------------------------------------------------------------------
# Alerts. Turned on at Floor 6, once Sentinel is running on the box: before that, the missing
# heartbeat alarm would (correctly) email you that Sentinel is down.
# ---------------------------------------------------------------------------------------------
resource "aws_sns_topic" "alerts" {
  count = var.alarms_enabled ? 1 : 0
  name  = "sentinel-alerts"
}

# AWS emails a confirmation link first. Until you click it, no alarm reaches you.
resource "aws_sns_topic_subscription" "email" {
  count     = var.alarms_enabled ? 1 : 0
  topic_arn = aws_sns_topic.alerts[0].arn
  protocol  = "email"
  endpoint  = var.alert_email
}

resource "aws_cloudwatch_metric_alarm" "incident_opened" {
  count = var.alarms_enabled ? 1 : 0

  alarm_name          = "sentinel-incident-opened"
  alarm_description   = "Sentinel opened an incident: a watched service failed its checks."
  namespace           = local.metric_namespace
  metric_name         = "IncidentsOpened"
  statistic           = "Sum"
  period              = 60
  evaluation_periods  = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 1
  treat_missing_data  = "notBreaching" # no incident lines = all good
  alarm_actions       = [aws_sns_topic.alerts[0].arn]
  ok_actions          = [aws_sns_topic.alerts[0].arn]
}

# Who watches the watcher? This alarm does. No heartbeat for 5 minutes = Sentinel is down.
resource "aws_cloudwatch_metric_alarm" "heartbeat_missing" {
  count = var.alarms_enabled ? 1 : 0

  alarm_name          = "sentinel-heartbeat-missing"
  alarm_description   = "Sentinel is down: no heartbeat line for ${var.heartbeat_minutes} minutes."
  namespace           = local.metric_namespace
  metric_name         = "Heartbeat"
  statistic           = "Sum"
  period              = 60
  evaluation_periods  = var.heartbeat_minutes
  comparison_operator = "LessThanThreshold"
  threshold           = 1
  treat_missing_data  = "breaching" # silence is exactly the failure we're looking for
  alarm_actions       = [aws_sns_topic.alerts[0].arn]
  ok_actions          = [aws_sns_topic.alerts[0].arn]
}

# The server itself: if AWS's hardware check fails, move the instance to healthy hardware
# (same id, same disk) and email you.
resource "aws_cloudwatch_metric_alarm" "instance_recover" {
  count = var.alarms_enabled ? 1 : 0

  alarm_name          = "sentinel-instance-recover"
  alarm_description   = "EC2 system status check failed: recovering the instance."
  namespace           = "AWS/EC2"
  metric_name         = "StatusCheckFailed_System"
  statistic           = "Maximum"
  period              = 60
  evaluation_periods  = 2
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 1
  dimensions          = { InstanceId = var.instance_id }
  alarm_actions = [
    "arn:${data.aws_partition.current.partition}:automate:${data.aws_region.current.region}:ec2:recover",
    aws_sns_topic.alerts[0].arn,
  ]
}
