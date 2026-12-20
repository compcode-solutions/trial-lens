resource "aws_lb" "main" {
  name                       = "triallens"
  load_balancer_type         = "application"
  subnets                    = aws_subnet.public[*].id
  security_groups            = [aws_security_group.this["alb"].id]
  drop_invalid_header_fields = true
  idle_timeout               = 120 # an agent answer can take five model calls
}

resource "aws_lb_target_group" "web" {
  name        = "triallens-web"
  port        = 3000
  protocol    = "HTTP"
  target_type = "ip"
  vpc_id      = aws_vpc.main.id
  health_check {
    path = "/"
  }
}

# The security group lets in CloudFront only, but that is every customer's CloudFront. The header proves it is ours.
resource "random_password" "origin" {
  length  = 40
  special = false
}

resource "aws_lb_listener" "http" {
  load_balancer_arn = aws_lb.main.arn
  port              = 80
  protocol          = "HTTP"
  default_action {
    type = "fixed-response"
    fixed_response {
      content_type = "text/plain"
      message_body = "Not found"
      status_code  = "404"
    }
  }
}

resource "aws_lb_listener_rule" "ours" {
  listener_arn = aws_lb_listener.http.arn
  priority     = 1
  action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.web.arn
  }
  condition {
    http_header {
      http_header_name = "X-Origin-Key"
      values           = [random_password.origin.result]
    }
  }
}

data "aws_cloudfront_cache_policy" "this" {
  for_each = toset(["CachingOptimized", "CachingDisabled"])
  name     = "Managed-${each.key}"
}

# Passes the visitor's headers on (a question is JSON, so Content-Type must arrive), but not the Host.
data "aws_cloudfront_origin_request_policy" "viewer" {
  name = "Managed-AllViewerExceptHostHeader"
}

resource "aws_cloudfront_distribution" "main" {
  enabled         = true
  is_ipv6_enabled = true
  aliases         = [var.domain]
  price_class     = "PriceClass_200" # includes India

  origin {
    origin_id   = "web"
    domain_name = aws_lb.main.dns_name
    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "http-only"
      origin_ssl_protocols   = ["TLSv1.2"]
      origin_read_timeout    = 60
    }
    custom_header {
      name  = "X-Origin-Key"
      value = random_password.origin.result
    }
  }

  # Questions and pages are never cached; the built files have their hash in the name and are.
  default_cache_behavior {
    target_origin_id       = "web"
    viewer_protocol_policy = "redirect-to-https"
    allowed_methods        = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
    cached_methods         = ["GET", "HEAD"]
    cache_policy_id        = data.aws_cloudfront_cache_policy.this["CachingDisabled"].id

    origin_request_policy_id = data.aws_cloudfront_origin_request_policy.viewer.id
  }

  ordered_cache_behavior {
    path_pattern           = "/_next/static/*"
    target_origin_id       = "web"
    viewer_protocol_policy = "redirect-to-https"
    allowed_methods        = ["GET", "HEAD"]
    cached_methods         = ["GET", "HEAD"]
    cache_policy_id        = data.aws_cloudfront_cache_policy.this["CachingOptimized"].id
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    acm_certificate_arn      = var.cloudfront_certificate_arn
    ssl_support_method       = "sni-only"
    minimum_protocol_version = "TLSv1.2_2021"
  }
}

output "cloudfront_name" {
  description = "Point the domain's CNAME here."
  value       = aws_cloudfront_distribution.main.domain_name
}
