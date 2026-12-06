# Reference invoices

These invoices exercise file formats and validators. They are public test cases, and their identifiers and payment data are fixture values.

| Fixture | Source | How to obtain |
| --- | --- | --- |
| [XRechnung UBL](kosit/01.01a-INVOICE_ubl.xml) and [XRechnung CII](kosit/01.01a-INVOICE_uncefact.xml) | KoSIT business case 01.01, XRechnung 3.0.2 test suite v2026-08-31, commit `44c3905c69ca236aa3b94c04be1b7e9bd066ba03`. [Upstream source directory](https://github.com/itplr-kosit/xrechnung-testsuite/tree/44c3905c69ca236aa3b94c04be1b7e9bd066ba03/src/test/business-cases/standard) | Checked into this directory unchanged with the [upstream Apache-2.0 license](kosit/LICENSE) and [hashes](SHA256SUMS). |
| ZUGFeRD 2.5.2 / EN16931 hybrid PDF | FeRD/AWV case E05.01, release dated 22 September 2026. Member `EN_16931/E05_Einfach/E05_01_Einfach_fx.pdf`. [Publisher release](https://awv-git.de/outreach/examples/-/releases/Beispiele_Bereitstellung_ZF_2_5_2_22_09_2026) | Run `make fetch-samples` from the repository root with Python 3.13 or newer. It checks the ZIP and PDF hashes and saves the file to `samples/downloaded/ferd-2.5.2.pdf`, which Git ignores. |

The expected FeRD archive SHA-256 is `2471cb1177f371cf54d0479f12c1d6df4afcee58f5a52eaa1d52e5eea04689f4`. The invoice SHA-256 is `104dfd2bd816d1397411278bf7443b51c20828bb9983256ce39a6b05607a293a`. FeRD/AWV publishes the samples under its terms. The repository's MIT grant applies to project material. [FeRD examples](https://www.ferd-net.de/faqs/zugferd-beispielrechnungen) · [FeRD terms](https://www.ferd-net.de/en/ueber-uns/ressourcen-1/veroeffentlichungen/disclaimer-and-rights-of-use-zugferd)

## Reproduce the reference validation

Download these artifacts and unpack the KoSIT configuration into a `kosit-config` directory. The commands below assume the two JARs are in your working directory and that you run from the project root. Java 21 was used for the verification.

| Artifact | SHA-256 |
| --- | --- |
| [KoSIT Validator 1.6.3 standalone JAR](https://github.com/itplr-kosit/validator/releases/tag/v1.6.3) | `799e64befca97d4080e03608c80b85dd5a5ecc5f4ae4f35d1116ec2855b9a7c9` |
| [KoSIT XRechnung 3.0.2 configuration v2026-08-31 ZIP](https://github.com/itplr-kosit/validator-configuration-xrechnung/releases/tag/v2026-08-31) | `2530cd107c414511c5d0462ec10f886910395abfca820db82e83d70bf01221a8` |
| [Mustang CLI 2.26.0 JAR](https://github.com/ZUGFeRD/mustangproject/releases/tag/core-2.26.0) | `42d7868cb68264874a7b8cab4c3587b03b23ccc7cd72373da917f66758bb9736` |

```sh
make check
make fetch-samples
mkdir -p .local/reports
java -jar validator-1.6.3-standalone.jar -s kosit-config/scenarios.xml \
  -r kosit-config -o .local/reports samples/kosit/*.xml
java -jar Mustang-CLI-2.26.0.jar --action validate \
  --source samples/downloaded/ferd-2.5.2.pdf > .local/reports/ferd-2.5.2.xml
```

| Observed on 5 December 2026 | Result |
| --- | --- |
| KoSIT UBL and CII | Both accepted. Each report includes the delivery/service date warning `BR-DE-TMP-32`. |
| FeRD/AWV ZUGFeRD 2.5.2 | Mustang reports valid PDF/A-3u, valid embedded XML and a valid overall EN16931 result. Seven notices concern additional XRechnung requirements. |
| FeRD/AWV ZUGFeRD 2.6.0 | One official EN16931 example also passed Mustang's current rules. Mustang 2.26.0 uses the pinned 2.5-series validation resources, so this is a compatibility smoke check. Full 2.6.0 support requires the matching rules and a wider corpus. [FeRD/AWV 2.6.0 examples](https://awv-git.de/outreach/examples/-/releases/Beispiele_ZUGFeRD_2_6_0_02_12_2026) |

The repository also includes the [labeled synthetic PDF and scan benchmark](m2/README.md) with a held-out split. The [M4 synthetic ERP layout](m4/erp-layout.csv) derives from the [M3 batch](m3/outbound.csv) and uses explicit [versioned column aliases](m4/erp-layout-profile.json). [Local EXTF observation](m4/datev-rehearsal-observation.json) records the released synthetic row and original hashes.
