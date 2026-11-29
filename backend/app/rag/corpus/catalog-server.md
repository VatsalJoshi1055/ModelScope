Harborline Civic Archives catalog server runbook, internal copy CS-2026-06.

This runbook describes the private catalog host used by the archives. The host is not listed in public DNS and it is not the city website.

Catalogers reach it only from the staff network. A connection that leaves the staff network cannot resolve the name.

The catalog server hostname is reed-03.harborline.internal. Staff type that hostname into the catalog client on the staff network. They do not use a public web address.

The nightly backup window starts at 02:10 and ends at 02:40. During that window the catalog client shows a maintenance banner and will not save edits.

Catalogers finish the open record before 02:10. The backup copies the catalog store to the locked cabinet server. It does not copy map scans or glass plate images.

The recovery contact extension is 2144. After a failed backup, staff call extension 2144 and read the banner text. They do the same if the catalog client cannot open.

They do not reboot reed-03 themselves. The recovery contact confirms whether the backup window is still running before any restart.

The runbook hint posted inside the staff cabinet is north stair. That hint only reminds staff which stair leads to the facilities cabinet.

It is not a password, and it is not accepted by the catalog client. Passwords are issued separately by the recovery contact and are never written in this runbook.

If the hostname does not resolve, staff stay on the staff network and call extension 2144. They do not email the hostname to a personal account.
