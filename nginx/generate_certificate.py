#!/usr/bin/env python3
import os

from OpenSSL import crypto


def cert_gen():
    KEY_FILE = "./private/self_ssl_certs.key"
    CERT_FILE = "./certs/self_ssl_certs.pem"

    if os.path.exists(KEY_FILE) and os.path.exists(CERT_FILE):
        print("Certificate and key already exist. Skipping generation.")
        return

    email_address = "dev@localhost"
    common_name = "localhost"
    country_name = "XX"
    locality_name = "Localhost"
    state_name = "Dev"
    organization_name = "Local development"
    organization_unit_name = "Dev"
    serial_number = 0
    validity_start = 0
    validity_end = 10 * 365 * 24 * 60 * 60

    # Generate the private key
    k = crypto.PKey()
    k.generate_key(crypto.TYPE_RSA, 4096)

    # Create a self-signed certificate
    cert = crypto.X509()
    cert.get_subject().C = country_name
    cert.get_subject().ST = state_name
    cert.get_subject().L = locality_name
    cert.get_subject().O = organization_name
    cert.get_subject().OU = organization_unit_name
    cert.get_subject().CN = common_name
    cert.get_subject().emailAddress = email_address
    cert.set_serial_number(serial_number)
    cert.gmtime_adj_notBefore(validity_start)
    cert.gmtime_adj_notAfter(validity_end)
    cert.set_issuer(cert.get_subject())
    cert.set_pubkey(k)
    cert.sign(k, "sha512")

    # Ensure directories exist
    os.makedirs(os.path.dirname(KEY_FILE), exist_ok=True)
    os.makedirs(os.path.dirname(CERT_FILE), exist_ok=True)

    # Write the private key to a PEM file
    with open(KEY_FILE, "wt") as f:
        f.write(crypto.dump_privatekey(crypto.FILETYPE_PEM, k).decode("utf-8"))

    # Write the certificate to a PEM file
    with open(CERT_FILE, "wt") as f:
        f.write(crypto.dump_certificate(crypto.FILETYPE_PEM, cert).decode("utf-8"))


cert_gen()
