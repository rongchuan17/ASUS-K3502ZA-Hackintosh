/*
 * Intel ACPI Component Architecture
 * AML/ASL+ Disassembler version 20250807 (64-bit version)
 * Copyright (c) 2000 - 2025 Intel Corporation
 * 
 * Disassembling to symbolic ASL+ operators
 *
 * Disassembly of SSDT-PTSMARK.aml
 *
 * Original Table Header:
 *     Signature        "SSDT"
 *     Length           0x00000108 (264)
 *     Revision         0x02
 *     Checksum         0xC8
 *     OEM ID           "OC"
 *     OEM Table ID     "PTSMARK"
 *     OEM Revision     0x00000001 (1)
 *     Compiler ID      "INTL"
 *     Compiler Version 0x20250807 (539297799)
 */
DefinitionBlock ("", "SSDT", 2, "OC", "PTSMARK", 0x00000001)
{
    External (NOPE, UnknownObj)
    External (PTSX, MethodObj)    // 1 Arguments
    External (WAKX, MethodObj)    // 1 Arguments

    Scope (\)
    {
        OperationRegion (RTCM, SystemIO, 0x70, 0x02)
        Field (RTCM, ByteAcc, NoLock, Preserve)
        {
            RIDX,   8, 
            RDAT,   8
        }

        Device (PTSM)
        {
            Name (_HID, "PTSM0001")  // _HID: Hardware ID
            Method (_INI, 0, NotSerialized)  // _INI: Initialize
            {
                RIDX = 0x61
                RDAT = 0xAA
                RIDX = 0x61
                Local0 = RDAT /* \RDAT */
                If ((Local0 == 0xAA))
                {
                    RIDX = 0x62
                    RDAT = 0xBB
                }
                Else
                {
                    RIDX = 0x62
                    RDAT = 0xCC
                }

                \NOPE = Zero
            }
        }

        Method (_PTS, 1, NotSerialized)  // _PTS: Prepare To Sleep
        {
            RIDX = 0x60
            RDAT = One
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

