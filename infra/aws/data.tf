resource "random_password" "db" {
  length  = 32
  special = false # it goes into a connection address
}

resource "aws_db_subnet_group" "main" {
  name       = "triallens"
  subnet_ids = aws_subnet.private[*].id
}

resource "aws_db_parameter_group" "main" {
  name   = "triallens-pg16"
  family = "postgres16"
  parameter {
    name  = "rds.force_ssl"
    value = "1"
  }
}

# pgvector ships with RDS for PostgreSQL 16; the app runs CREATE EXTENSION itself at start.
resource "aws_db_instance" "main" {
  identifier                = "triallens"
  engine                    = "postgres"
  engine_version            = "16"
  instance_class            = "db.t4g.small"
  allocated_storage         = 20
  max_allocated_storage     = 100
  storage_type              = "gp3"
  storage_encrypted         = true
  db_name                   = "trials"
  username                  = "trials"
  password                  = random_password.db.result
  db_subnet_group_name      = aws_db_subnet_group.main.name
  vpc_security_group_ids    = [aws_security_group.this["db"].id]
  parameter_group_name      = aws_db_parameter_group.main.name
  multi_az                  = var.production
  deletion_protection       = var.production
  backup_retention_period   = 7
  skip_final_snapshot       = !var.production
  final_snapshot_identifier = "triallens-last"
}

# The registry's own JSON, kept as it arrived after the scrub, so the index can be rebuilt from it.
resource "aws_s3_bucket" "raw" {
  bucket_prefix = "triallens-raw-"
}

resource "aws_s3_bucket_public_access_block" "raw" {
  bucket                  = aws_s3_bucket.raw.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "raw" {
  bucket = aws_s3_bucket.raw.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_secretsmanager_secret" "database_url" {
  name_prefix = "triallens-database-url-"
}

# Note: this value is also in the Terraform state, so the state needs the same protection as the secret.
resource "aws_secretsmanager_secret_version" "database_url" {
  secret_id     = aws_secretsmanager_secret.database_url.id
  secret_string = "postgresql://${aws_db_instance.main.username}:${random_password.db.result}@${aws_db_instance.main.endpoint}/${aws_db_instance.main.db_name}?sslmode=require"
}

# Empty on purpose: a person puts the key in by hand, so it is never in code or state.
resource "aws_secretsmanager_secret" "llm_api_key" {
  name_prefix = "triallens-llm-api-key-"
}
