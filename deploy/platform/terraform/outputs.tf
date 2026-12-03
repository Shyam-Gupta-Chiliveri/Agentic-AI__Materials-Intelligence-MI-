output "public_ip" {
  value = oci_core_instance.platform.public_ip
}

output "instance_id" {
  value = oci_core_instance.platform.id
}

output "grafana_url" {
  value = "https://shyam-gupta-chiliveri.github.io/materials-intelligence/"
}
