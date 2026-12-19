resource "aws_ecs_cluster" "main" {
  name = "triallens"
}

resource "aws_service_discovery_http_namespace" "main" {
  name = "triallens"
}

resource "aws_cloudwatch_log_group" "main" {
  name              = "/triallens"
  retention_in_days = 30
}

data "aws_iam_policy_document" "ecs_tasks" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

# Starts the containers: pulls images, writes logs, reads the two secrets and nothing else.
resource "aws_iam_role" "start" {
  name               = "triallens-start"
  assume_role_policy = data.aws_iam_policy_document.ecs_tasks.json
}

resource "aws_iam_role_policy_attachment" "start" {
  role       = aws_iam_role.start.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

resource "aws_iam_role_policy" "secrets" {
  name = "read-own-secrets"
  role = aws_iam_role.start.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "secretsmanager:GetSecretValue"
      Resource = [aws_secretsmanager_secret.database_url.arn, aws_secretsmanager_secret.llm_api_key.arn]
    }]
  })
}

# What the API itself may do once it runs: read the raw records.
resource "aws_iam_role" "api" {
  name               = "triallens-api"
  assume_role_policy = data.aws_iam_policy_document.ecs_tasks.json
}

resource "aws_iam_role_policy" "api" {
  name = "read-raw-records"
  role = aws_iam_role.api.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = "s3:ListBucket", Resource = aws_s3_bucket.raw.arn },
      { Effect = "Allow", Action = "s3:GetObject", Resource = "${aws_s3_bucket.raw.arn}/*" },
    ]
  })
}

locals {
  copies = var.production ? 2 : 1
  services = {
    api = {
      image = var.api_image
      port  = 8000
      cpu   = 512
      mem   = 1024
      env   = { LLM_BASE_URL = var.llm_base_url, LLM_MODEL = var.llm_model }
      secrets = {
        DATABASE_URL = aws_secretsmanager_secret.database_url.arn
        LLM_API_KEY  = aws_secretsmanager_secret.llm_api_key.arn
      }
    }
    web = {
      image = var.web_image
      port  = 3000
      cpu   = 256
      mem   = 512
      # Next reads API_URL while it is built, so the image must be built with http://api:8000.
      env     = { HOSTNAME = "0.0.0.0" }
      secrets = {}
    }
  }
}

resource "aws_ecs_task_definition" "this" {
  for_each                 = local.services
  family                   = "triallens-${each.key}"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = each.value.cpu
  memory                   = each.value.mem
  execution_role_arn       = aws_iam_role.start.arn
  task_role_arn            = each.key == "api" ? aws_iam_role.api.arn : null
  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = "ARM64"
  }
  container_definitions = jsonencode([{
    name         = each.key
    image        = each.value.image
    essential    = true
    portMappings = [{ name = each.key, containerPort = each.value.port, appProtocol = "http" }]
    environment  = [for k, v in each.value.env : { name = k, value = v }]
    secrets      = [for k, v in each.value.secrets : { name = k, valueFrom = v }]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.main.name
        awslogs-region        = var.region
        awslogs-stream-prefix = each.key
      }
    }
  }])
}

resource "aws_ecs_service" "this" {
  for_each        = local.services
  name            = each.key
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.this[each.key].arn
  desired_count   = local.copies
  launch_type     = "FARGATE"

  network_configuration {
    subnets         = aws_subnet.private[*].id
    security_groups = [aws_security_group.this[each.key].id]
  }

  # A version that does not come up healthy is put back by itself.
  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  service_connect_configuration {
    enabled   = true
    namespace = aws_service_discovery_http_namespace.main.arn
    dynamic "service" {
      for_each = each.key == "api" ? [1] : []
      content {
        port_name = "api"
        client_alias {
          port     = 8000
          dns_name = "api"
        }
      }
    }
  }

  dynamic "load_balancer" {
    for_each = each.key == "web" ? [1] : []
    content {
      target_group_arn = aws_lb_target_group.web.arn
      container_name   = "web"
      container_port   = 3000
    }
  }

  depends_on = [aws_lb_listener.http]

  lifecycle {
    ignore_changes = [desired_count] # autoscaling owns it
  }
}

resource "aws_appautoscaling_target" "this" {
  for_each           = local.services
  service_namespace  = "ecs"
  resource_id        = "service/${aws_ecs_cluster.main.name}/${aws_ecs_service.this[each.key].name}"
  scalable_dimension = "ecs:service:DesiredCount"
  min_capacity       = local.copies
  max_capacity       = 4
}

resource "aws_appautoscaling_policy" "cpu" {
  for_each           = local.services
  name               = "cpu-60"
  policy_type        = "TargetTrackingScaling"
  service_namespace  = aws_appautoscaling_target.this[each.key].service_namespace
  resource_id        = aws_appautoscaling_target.this[each.key].resource_id
  scalable_dimension = aws_appautoscaling_target.this[each.key].scalable_dimension
  target_tracking_scaling_policy_configuration {
    target_value = 60
    predefined_metric_specification {
      predefined_metric_type = "ECSServiceAverageCPUUtilization"
    }
  }
}
