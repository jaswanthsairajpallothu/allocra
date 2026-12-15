output "postgres_connection_name" {
  value = google_sql_database_instance.postgres.connection_name
}

output "redis_host" {
  value = var.enable_memorystore ? google_redis_instance.cache[0].host : null
}

output "objects_bucket" {
  value = google_storage_bucket.objects.name
}

output "domain_events_topic" {
  value = google_pubsub_topic.domain_events.name
}
