# fNIRS system setup

## Hardware

| Component | Identification |
|---|---|
| fNIRS system | Original NIRx NIRSport 8×8 |
| Internal DAQ | NI USB-6212 (OEM) |
| NI MAX name | `Dev1` |
| Serial number | `01BB002F` (hex), `29032495` (decimal) |
| USB hardware ID | `USB\\VID_3923&PID_7361\\01BB002F` |
| Driver service | `nixsrkw` |
| Optodes | Eight red source and eight blue detector optodes |
| Test object | NIRx static/test phantom board |

Before the NI driver was installed, the device appeared as `USB\\VID_3923&PID_7269` with no driver.

## Computer and software

| Item | Version |
|---|---|
| Operating system | Windows 11, build 26200 |
| NI-DAQmx | 2026 Q3 |
| NIRStar | 15.3 (installed; connection to the NIRSport not yet tested) |
| Python | 3.14.4 |
| `nidaqmx` | 1.6.0 |
| NumPy | 2.5.2 |

## Verified behavior

- NI MAX and Python identify the same NI USB-6212 (OEM) by serial number.
- Python can read `Dev1/ai0:15` at 1000 samples/s per channel with a ±10 V input range.
- After discarding the first 0.5 s, channel means were approximately −0.025 to +0.049 V and standard deviations were approximately 0.0011 to 0.0021 V.
- No analog or digital output lines have been driven because their functions and safe levels are not established.

This verifies communication with the internal DAQ, but it does not yet verify optical acquisition by the NIRSport.

## Test programs

- `fNIRS-test/locate-device.py` — identifies the DAQ and enumerates its channels.
- `fNIRS-test/analog-readonly.py` — records all analog inputs without driving outputs.

## Methods-ready description of the current state

An original NIRx NIRSport 8×8 system was connected by USB to a Windows 11 computer. Its internal NI USB-6212 (OEM) data-acquisition device was accessed using NI-DAQmx 2026 Q3 and Python 3.14.4 with `nidaqmx` 1.6.0. Read-only acquisition from 16 analog inputs was verified, but detector sensitivity to changes in optical coupling was not established.

## Hardware references

1. NIRx Medical Technologies. *NIRSport 8×8 User Manual*, revision 3.0, 2015. https://support.nirx.de/wp-content/uploads/2016/06/NIRSport88-UserManual-2015-09-R30-inkl.-Baseplate.pdf
2. National Instruments. *NI USB-621x OEM User Guide*. https://download.ni.com/support/manuals/372083c.pdf
