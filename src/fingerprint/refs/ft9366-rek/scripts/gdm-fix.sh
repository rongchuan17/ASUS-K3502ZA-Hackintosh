#!/bin/bash
# GDM fingerprint: give the flaky FocalTech sensor more tries/time before falling back
set -e
if [ ! -d /etc/authselect/custom/focaltech ]; then
  authselect create-profile focaltech -b local
fi
sed -i -E 's/^(auth\s+\S+\s+pam_fprintd\.so).*/\1 max-tries=10 timeout=60/' \
  /etc/authselect/custom/focaltech/fingerprint-auth
authselect select custom/focaltech with-silent-lastlog with-fingerprint with-mdns4
grep -H pam_fprintd /etc/pam.d/fingerprint-auth /etc/pam.d/system-auth
