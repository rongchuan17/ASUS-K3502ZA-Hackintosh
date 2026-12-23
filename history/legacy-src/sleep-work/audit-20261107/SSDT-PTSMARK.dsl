/*
 * SSDT-PTSMARK: cross-reset boundary marker for the ACPI sleep path.
 * Requires DSDT renames:
 *   Method(_PTS) 14 42 05 5F 50 54 53 -> 14 42 05 50 54 53 58 (PTSX)
 *   Method(_WAK) 14 43 04 5F 57 41 4B -> 14 43 04 57 41 4B 58 (WAKX)
 *
 * Marker bytes (CMOS/RTC, all verified 0x00 stable in Linux dump):
 *   0x60: 01 = _PTS entered, 02 = original _PTS returned, 03 = _WAK entered
 *   0x61: 0xAA written by PTSM._INI (boot sentinel)
 *   0x62: 0xBB if 0x61 read back as 0xAA, 0xCC if readback failed,
 *         0x00 if _INI never ran
 */
DefinitionBlock ("", "SSDT", 2, "OC", "PTSMARK", 0x00000001)
{
    External (PTSX, MethodObj)
    External (WAKX, MethodObj)
    External (\NOPE, UnknownObj)

    Scope (\)
    {
        OperationRegion (RTCM, SystemIO, 0x70, 0x02)
        Field (RTCM, ByteAcc, NoLock, Preserve)
        {
            RIDX, 8,
            RDAT, 8
        }

        Device (PTSM)
        {
            Name (_HID, "PTSM0001")
            Method (_INI, 0, NotSerialized)
            {
                RIDX = 0x61
                RDAT = 0xAA
                RIDX = 0x61
                Local0 = RDAT
                If (Local0 == 0xAA)
                {
                    RIDX = 0x62
                    RDAT = 0xBB
                }
                Else
                {
                    RIDX = 0x62
                    RDAT = 0xCC
                }
                Store (Zero, \NOPE)  // deliberate AE_NOT_FOUND proves _INI ran
            }
        }

        Method (_PTS, 1, NotSerialized)  // _PTS: Prepare To Sleep
        {
            RIDX = 0x60
            RDAT = 0x01
            PTSX (Arg0)
            RIDX = 0x60
            RDAT = 0x02
        }

        Method (_WAK, 1, NotSerialized)  // _WAK: Wake
        {
            RIDX = 0x60
            RDAT = 0x03
            Return (WAKX (Arg0))
        }
    }
}
