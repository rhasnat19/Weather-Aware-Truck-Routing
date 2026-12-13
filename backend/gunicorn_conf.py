# On and to stdout here, so the log never depends on the host's own arguments.
accesslog = "-"
# The default line carries the query string (search text), client address and user agent.
access_log_format = "%(m)s %(U)s %(s)s %(M)sms"
# No proxy in front sets SCRIPT_NAME or PATH_INFO; trusted, a client's own would rewrite the path.
forwarder_headers = ""
