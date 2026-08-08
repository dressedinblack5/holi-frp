#!/system/bin/sh
# Install-time banner. No custom install logic needed (SKIPUNZIP not set),
# so the default installer places module.prop + scripts + sepolicy.rule.
ui_print "SELinux Permissive module"
ui_print "WARNING: lowers device security (all domains permissive)"
ui_print "Will NOT work on always-enforcing kernels (e.g. stock Samsung)"