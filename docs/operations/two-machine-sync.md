# Two-machine sync check

Verifies that AstraVCS sync works between two separate machines, which the sandbox used for development cannot do.

## Requirements

- Machine A runs the server. Machine B runs the client.
- Machine B can reach machine A's port.
- Python 3.12, `curl`, and the repository checked out on both machines.

## Steps

1. **Machine A, start the server.** Pick a data directory and port. The script creates a bootstrap token on first run.

       tools/two_machine_check.sh server /var/lib/astravcs 8080

   For internet-facing use, put TLS in front (for example a reverse proxy serving `https://`). The reference server itself does not terminate TLS.

2. **Machine A, create the repository** (once). Use the bootstrap token.

       ASTRA_TOKEN="$(cat /var/lib/astravcs/bootstrap.tok)" \
         tools/two_machine_check.sh create-repo http://MACHINE_A:8080 demo

3. **Machine B, run the client check.** Use an `https://` URL when TLS is in front. For a plain `http://` LAN, set the trusted-network override on this machine only.

       ASTRA_TOKEN=... ASTRA_ALLOW_INSECURE_HTTP=1 \
         tools/two_machine_check.sh client http://MACHINE_A:8080 demo

   The client refuses plain `http://` to non-loopback hosts unless `ASTRA_ALLOW_INSECURE_HTTP=1` is set.

## Expected result

The final line is `PASS: second clone matches the pushed file and fsck is clean`. Any other result is a failure. Report the output and the work directory it names.

## Status

This procedure has been run end to end on a single host over loopback. It has not yet been run across two machines. Until someone does, the cross-machine behaviour is unverified.
