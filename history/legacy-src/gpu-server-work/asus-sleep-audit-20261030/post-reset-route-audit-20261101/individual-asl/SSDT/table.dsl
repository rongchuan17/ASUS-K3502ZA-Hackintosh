/*
 * Intel ACPI Component Architecture
 * AML/ASL+ Disassembler version 20250807 (64-bit version)
 * Copyright (c) 2000 - 2025 Intel Corporation
 * 
 * Disassembling to symbolic ASL+ operators
 *
 * Disassembly of table.aml
 *
 * Original Table Header:
 *     Signature        "SSDT"
 *     Length           0x00004346 (17222)
 *     Revision         0x02
 *     Checksum         0x8C
 *     OEM ID           "DptfTb"
 *     OEM Table ID     "DptfTabl"
 *     OEM Revision     0x00001000 (4096)
 *     Compiler ID      "INTL"
 *     Compiler Version 0x20200717 (538969879)
 */
DefinitionBlock ("", "SSDT", 2, "DptfTb", "DptfTabl", 0x00001000)
{
    External (_SB_.AAC0, FieldUnitObj)
    External (_SB_.ACRT, FieldUnitObj)
    External (_SB_.APSV, FieldUnitObj)
    External (_SB_.CBMI, FieldUnitObj)
    External (_SB_.CFGD, FieldUnitObj)
    External (_SB_.CLVL, FieldUnitObj)
    External (_SB_.CPPC, FieldUnitObj)
    External (_SB_.CTC0, FieldUnitObj)
    External (_SB_.CTC1, FieldUnitObj)
    External (_SB_.CTC2, FieldUnitObj)
    External (_SB_.OSCP, IntObj)
    External (_SB_.PAGD, DeviceObj)
    External (_SB_.PAGD._PUR, PkgObj)
    External (_SB_.PAGD._STA, MethodObj)    // 0 Arguments
    External (_SB_.PC00, DeviceObj)
    External (_SB_.PC00.LPCB.EC0_, DeviceObj)
    External (_SB_.PC00.LPCB.EC0_.ECAV, MethodObj)    // 0 Arguments
    External (_SB_.PC00.LPCB.EC0_.RR_M, MethodObj)    // 1 Arguments
    External (_SB_.PC00.LPCB.EC0_.WR_M, MethodObj)    // 2 Arguments
    External (_SB_.PC00.LPCB.H_EC, DeviceObj)
    External (_SB_.PC00.LPCB.H_EC.ACUR, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.AP01, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.AP02, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.AP10, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.ARTG, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.AVOL, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.B1FC, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.B1RC, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.BICC, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.BMAX, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.CFAN, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.CFSP, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.CHGR, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.CMDR, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.CPUP, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.CTYP, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.DFSP, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.ECAV, IntObj)
    External (_SB_.PC00.LPCB.H_EC.ECF2, OpRegionObj)
    External (_SB_.PC00.LPCB.H_EC.ECMD, MethodObj)    // 1 Arguments
    External (_SB_.PC00.LPCB.H_EC.ECWT, MethodObj)    // 2 Arguments
    External (_SB_.PC00.LPCB.H_EC.FCHG, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.GFSP, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.HYST, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.PBSS, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.PECH, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.PENV, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.PINV, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.PLMX, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.PMAX, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.PPSH, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.PPSL, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.PPWR, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.PROP, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.PSOC, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.PSTP, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.PWRT, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.TSHT, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.TSI_, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.TSLT, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.TSR1, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.TSR2, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.TSR3, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.TSR4, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.TSR5, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.TSSR, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.UVTH, FieldUnitObj)
    External (_SB_.PC00.LPCB.H_EC.VMIN, FieldUnitObj)
    External (_SB_.PC00.MC__.MHBR, FieldUnitObj)
    External (_SB_.PC00.TCPU, DeviceObj)
    External (_SB_.PL10, FieldUnitObj)
    External (_SB_.PL11, FieldUnitObj)
    External (_SB_.PL12, FieldUnitObj)
    External (_SB_.PL20, FieldUnitObj)
    External (_SB_.PL21, FieldUnitObj)
    External (_SB_.PL22, FieldUnitObj)
    External (_SB_.PLW0, FieldUnitObj)
    External (_SB_.PLW1, FieldUnitObj)
    External (_SB_.PLW2, FieldUnitObj)
    External (_SB_.PR00, ProcessorObj)
    External (_SB_.PR00._PSS, MethodObj)    // 0 Arguments
    External (_SB_.PR00._TPC, IntObj)
    External (_SB_.PR00._TSD, MethodObj)    // 0 Arguments
    External (_SB_.PR00._TSS, MethodObj)    // 0 Arguments
    External (_SB_.PR00.LPSS, PkgObj)
    External (_SB_.PR00.TPSS, PkgObj)
    External (_SB_.PR00.TSMC, PkgObj)
    External (_SB_.PR00.TSMF, PkgObj)
    External (_SB_.PR01, ProcessorObj)
    External (_SB_.PR02, ProcessorObj)
    External (_SB_.PR03, ProcessorObj)
    External (_SB_.PR04, ProcessorObj)
    External (_SB_.PR05, ProcessorObj)
    External (_SB_.PR06, ProcessorObj)
    External (_SB_.PR07, ProcessorObj)
    External (_SB_.PR08, ProcessorObj)
    External (_SB_.PR09, ProcessorObj)
    External (_SB_.PR10, ProcessorObj)
    External (_SB_.PR11, ProcessorObj)
    External (_SB_.PR12, ProcessorObj)
    External (_SB_.PR13, ProcessorObj)
    External (_SB_.PR14, ProcessorObj)
    External (_SB_.PR15, ProcessorObj)
    External (_SB_.PR16, ProcessorObj)
    External (_SB_.PR17, ProcessorObj)
    External (_SB_.PR18, ProcessorObj)
    External (_SB_.PR19, ProcessorObj)
    External (_SB_.PR20, ProcessorObj)
    External (_SB_.PR21, ProcessorObj)
    External (_SB_.PR22, ProcessorObj)
    External (_SB_.PR23, ProcessorObj)
    External (_SB_.PR24, ProcessorObj)
    External (_SB_.PR25, ProcessorObj)
    External (_SB_.PR26, ProcessorObj)
    External (_SB_.PR27, ProcessorObj)
    External (_SB_.PR28, ProcessorObj)
    External (_SB_.PR29, ProcessorObj)
    External (_SB_.PR30, ProcessorObj)
    External (_SB_.PR31, ProcessorObj)
    External (_SB_.TAR0, FieldUnitObj)
    External (_SB_.TAR1, FieldUnitObj)
    External (_SB_.TAR2, FieldUnitObj)
    External (_TZ_.ETMD, IntObj)
    External (_TZ_.TZ00, ThermalZoneObj)
    External (ACTT, IntObj)
    External (ATPC, IntObj)
    External (BATR, IntObj)
    External (CHGE, IntObj)
    External (CRTT, IntObj)
    External (DCFE, IntObj)
    External (DPTF, IntObj)
    External (ECON, IntObj)
    External (FND1, IntObj)
    External (FND2, IntObj)
    External (FND3, IntObj)
    External (HIDW, MethodObj)    // 4 Arguments
    External (HIWC, MethodObj)    // 1 Arguments
    External (IN34, IntObj)
    External (ODV0, IntObj)
    External (ODV1, IntObj)
    External (ODV2, IntObj)
    External (ODV3, IntObj)
    External (ODV4, IntObj)
    External (ODV5, IntObj)
    External (PCHE, FieldUnitObj)
    External (PF00, IntObj)
    External (PLID, IntObj)
    External (PNHM, IntObj)
    External (PPPR, IntObj)
    External (PPSZ, IntObj)
    External (PSVT, IntObj)
    External (PTPC, IntObj)
    External (PWRE, IntObj)
    External (PWRS, IntObj)
    External (S1DE, IntObj)
    External (S2DE, IntObj)
    External (S3DE, IntObj)
    External (S4DE, IntObj)
    External (S5DE, IntObj)
    External (S6DE, IntObj)
    External (S6P2, IntObj)
    External (SADE, IntObj)
    External (SSP1, IntObj)
    External (SSP2, IntObj)
    External (SSP3, IntObj)
    External (SSP4, IntObj)
    External (SSP5, IntObj)
    External (TCNT, IntObj)
    External (TSOD, IntObj)

    Scope (\_SB)
    {
        Device (IETM)
        {
            Method (GHID, 1, Serialized)
            {
                If ((Arg0 == "IETM"))
                {
                    Return ("INTC1041")
                }

                If ((Arg0 == "SEN1"))
                {
                    Return ("INTC1046")
                }

                If ((Arg0 == "SEN2"))
                {
                    Return ("INTC1046")
                }

                If ((Arg0 == "SEN3"))
                {
                    Return ("INTC1046")
                }

                If ((Arg0 == "SEN4"))
                {
                    Return ("INTC1046")
                }

                If ((Arg0 == "SEN5"))
                {
                    Return ("INTC1046")
                }

                If ((Arg0 == "TPCH"))
                {
                    Return ("INTC1049")
                }

                If ((Arg0 == "TFN1"))
                {
                    Return ("INTC1048")
                }

                If ((Arg0 == "TFN2"))
                {
                    Return ("INTC1048")
                }

                If ((Arg0 == "TFN3"))
                {
                    Return ("INTC1048")
                }

                If ((Arg0 == "TPWR"))
                {
                    Return ("INTC1060")
                }

                If ((Arg0 == "1"))
                {
                    Return ("INTC1061")
                }

                If ((Arg0 == "CHRG"))
                {
                    Return ("INTC1046")
                }

                Return ("XXXX9999")
            }

            Name (_UID, "IETM")  // _UID: Unique ID
            Method (_HID, 0, NotSerialized)  // _HID: Hardware ID
            {
                Return (\_SB.IETM.GHID (_UID))
            }

            Method (_DSM, 4, Serialized)  // _DSM: Device-Specific Method
            {
                If (CondRefOf (HIWC))
                {
                    If (HIWC (Arg0))
                    {
                        If (CondRefOf (HIDW))
                        {
                            Return (HIDW (Arg0, Arg1, Arg2, Arg3))
                        }
                    }
                }

                Return (Buffer (One)
                {
                     0x00                                             // .
                })
            }

            Method (_STA, 0, NotSerialized)  // _STA: Status
            {
                If (((\DPTF == One) && (\IN34 == One)))
                {
                    Return (0x0F)
                }
                Else
                {
                    Return (Zero)
                }
            }

            Name (PTRP, Zero)
            Name (PSEM, Zero)
            Name (ATRP, Zero)
            Name (ASEM, Zero)
            Name (YTRP, Zero)
            Name (YSEM, Zero)
            Method (_OSC, 4, Serialized)  // _OSC: Operating System Capabilities
            {
                CreateDWordField (Arg3, Zero, STS1)
                CreateDWordField (Arg3, 0x04, CAP1)
                If ((Arg1 != One))
                {
                    STS1 &= 0xFFFFFF00
                    STS1 |= 0x0A
                    Return (Arg3)
                }

                If ((Arg2 != 0x02))
                {
                    STS1 &= 0xFFFFFF00
                    STS1 |= 0x02
                    Return (Arg3)
                }

                If (CondRefOf (\_SB.APSV))
                {
                    If ((PSEM == Zero))
                    {
                        PSEM = One
                        PTRP = \_SB.APSV /* External reference */
                    }
                }

                If (CondRefOf (\_SB.AAC0))
                {
                    If ((ASEM == Zero))
                    {
                        ASEM = One
                        ATRP = \_SB.AAC0 /* External reference */
                    }
                }

                If (CondRefOf (\_SB.ACRT))
                {
                    If ((YSEM == Zero))
                    {
                        YSEM = One
                        YTRP = \_SB.ACRT /* External reference */
                    }
                }

                If ((Arg0 == ToUUID ("b23ba85d-c8b7-3542-88de-8de2ffcfd698") /* Unknown UUID */))
                {
                    If (~(STS1 & One))
                    {
                        If ((CAP1 & One))
                        {
                            If ((CAP1 & 0x02))
                            {
                                \_SB.AAC0 = 0x6E
                                \_TZ.ETMD = Zero
                            }
                            Else
                            {
                                \_SB.AAC0 = ATRP /* \_SB_.IETM.ATRP */
                                \_TZ.ETMD = One
                            }

                            If ((CAP1 & 0x04))
                            {
                                \_SB.APSV = 0x6E
                            }
                            Else
                            {
                                \_SB.APSV = PTRP /* \_SB_.IETM.PTRP */
                            }

                            If ((CAP1 & 0x08))
                            {
                                \_SB.ACRT = 0xD2
                            }
                            Else
                            {
                                \_SB.ACRT = YTRP /* \_SB_.IETM.YTRP */
                            }

                            If (CondRefOf (\_TZ.TZ00))
                            {
                                Notify (\_TZ.TZ00, 0x81) // Information Change
                            }
                        }
                        Else
                        {
                            \_SB.ACRT = YTRP /* \_SB_.IETM.YTRP */
                            \_SB.APSV = PTRP /* \_SB_.IETM.PTRP */
                            \_SB.AAC0 = ATRP /* \_SB_.IETM.ATRP */
                            \_TZ.ETMD = One
                        }

                        If (CondRefOf (\_TZ.TZ00))
                        {
                            Notify (\_TZ.TZ00, 0x81) // Information Change
                        }
                    }

                    Return (Arg3)
                }

                Return (Arg3)
            }

            Method (DCFG, 0, NotSerialized)
            {
                Return (\DCFE) /* External reference */
            }

            Name (ODVX, Package (0x06)
            {
                Zero, 
                Zero, 
                Zero, 
                Zero, 
                Zero, 
                Zero
            })
            Method (ODVP, 0, Serialized)
            {
                ODVX [Zero] = \ODV0 /* External reference */
                ODVX [One] = \ODV1 /* External reference */
                ODVX [0x02] = \ODV2 /* External reference */
                ODVX [0x03] = \ODV3 /* External reference */
                ODVX [0x04] = \ODV4 /* External reference */
                ODVX [0x05] = \ODV5 /* External reference */
                Return (ODVX) /* \_SB_.IETM.ODVX */
            }
        }
    }

    Scope (\_SB.PC00.LPCB.EC0)
    {
        Mutex (PATM, 0x00)
        Method (_QF1, 0, NotSerialized)  // _Qxx: EC Query, xx=0x00-0xFF
        {
            Notify (\_SB.PC00.LPCB.EC0.SEN1, 0x90) // Device-Specific
        }

        Method (_QF2, 0, NotSerialized)  // _Qxx: EC Query, xx=0x00-0xFF
        {
            Notify (\_SB.PC00.LPCB.EC0.SEN1, 0x90) // Device-Specific
        }
    }

    Scope (\_SB.PC00.LPCB.EC0)
    {
        Device (SEN1)
        {
            Name (_UID, "SEN1")  // _UID: Unique ID
            Method (_HID, 0, NotSerialized)  // _HID: Hardware ID
            {
                Return (\_SB.IETM.GHID (_UID))
            }

            Name (_STR, Unicode ("Thermistor"))  // _STR: Description String
            Name (PTYP, 0x03)
            Name (CTYP, Zero)
            Name (PFLG, Zero)
            Method (_STA, 0, NotSerialized)  // _STA: Status
            {
                If ((\S1DE == One))
                {
                    Return (0x0F)
                }
                Else
                {
                    Return (Zero)
                }
            }

            Method (_TMP, 0, Serialized)  // _TMP: Temperature
            {
                If (\_SB.PC00.LPCB.EC0.ECAV ())
                {
                    Return (\_SB.IETM.CTOK (\_SB.PC00.LPCB.EC0.RR_M (0x07FB)))
                }
                Else
                {
                    Return (0x0BB8)
                }
            }

            Name (PATC, 0x02)
            Method (PAT0, 1, Serialized)
            {
                If (\_SB.PC00.LPCB.EC0.ECAV ())
                {
                    Local0 = Acquire (\_SB.PC00.LPCB.EC0.PATM, 0x0064)
                    If ((Local0 == Zero))
                    {
                        Local1 = \_SB.IETM.KTOC (Arg0)
                        \_SB.PC00.LPCB.EC0.WR_M (0x07F7, Local1)
                        Release (\_SB.PC00.LPCB.EC0.PATM)
                    }
                }
            }

            Method (PAT1, 1, Serialized)
            {
                If (\_SB.PC00.LPCB.EC0.ECAV ())
                {
                    Local0 = Acquire (\_SB.PC00.LPCB.EC0.PATM, 0x0064)
                    If ((Local0 == Zero))
                    {
                        Local1 = \_SB.IETM.KTOC (Arg0)
                        \_SB.PC00.LPCB.EC0.WR_M (0x07F9, Local1)
                        Release (\_SB.PC00.LPCB.EC0.PATM)
                    }
                }
            }

            Name (GTSH, 0x14)
            Name (LSTM, Zero)
            Method (_DTI, 1, NotSerialized)  // _DTI: Device Temperature Indication
            {
                LSTM = Arg0
                Notify (\_SB.PC00.LPCB.EC0.SEN1, 0x91) // Device-Specific
            }

            Method (_NTT, 0, NotSerialized)  // _NTT: Notification Temperature Threshold
            {
                Return (0x0ADE)
            }

            Name (S1AC, 0x3C)
            Name (S1A1, 0x32)
            Name (S1A2, 0x28)
            Name (S1PV, 0x41)
            Name (S1CC, 0x50)
            Name (S1C3, 0x46)
            Name (S1HP, 0x4B)
            Name (SSP1, Zero)
            Method (_TSP, 0, Serialized)  // _TSP: Thermal Sampling Period
            {
                Return (SSP1) /* \_SB_.PC00.LPCB.EC0_.SEN1.SSP1 */
            }

            Method (_AC0, 0, Serialized)  // _ACx: Active Cooling, x=0-9
            {
                Local1 = \_SB.IETM.CTOK (S1AC)
                If ((LSTM >= Local1))
                {
                    Return ((Local1 - 0x14))
                }
                Else
                {
                    Return (Local1)
                }
            }

            Method (_AC1, 0, Serialized)  // _ACx: Active Cooling, x=0-9
            {
                Return (\_SB.IETM.CTOK (S1A1))
            }

            Method (_AC2, 0, Serialized)  // _ACx: Active Cooling, x=0-9
            {
                Return (\_SB.IETM.CTOK (S1A2))
            }

            Method (_PSV, 0, Serialized)  // _PSV: Passive Temperature
            {
                Return (\_SB.IETM.CTOK (S1PV))
            }

            Method (_CRT, 0, Serialized)  // _CRT: Critical Temperature
            {
                Return (\_SB.IETM.CTOK (S1CC))
            }

            Method (_CR3, 0, Serialized)  // _CR3: Warm/Standby Temperature
            {
                Return (\_SB.IETM.CTOK (S1C3))
            }

            Method (_HOT, 0, Serialized)  // _HOT: Hot Temperature
            {
                Return (\_SB.IETM.CTOK (S1HP))
            }
        }
    }

    Scope (\_SB.PC00.LPCB.EC0)
    {
        Device (SEN2)
        {
            Name (_UID, "SEN2")  // _UID: Unique ID
            Method (_HID, 0, NotSerialized)  // _HID: Hardware ID
            {
                Return (\_SB.IETM.GHID (_UID))
            }

            Name (_STR, Unicode ("CPU sensor"))  // _STR: Description String
            Name (PTYP, 0x03)
            Name (CTYP, Zero)
            Name (PFLG, Zero)
            Method (_STA, 0, NotSerialized)  // _STA: Status
            {
                If ((\S2DE == One))
                {
                    Return (0x0F)
                }
                Else
                {
                    Return (Zero)
                }
            }

            Method (_TMP, 0, Serialized)  // _TMP: Temperature
            {
                If (\_SB.PC00.LPCB.EC0.ECAV ())
                {
                    Return (\_SB.IETM.CTOK (\_SB.PC00.LPCB.EC0.RR_M (0x07FC)))
                }
                Else
                {
                    Return (0x0BB8)
                }
            }

            Name (PATC, 0x02)
            Method (PAT0, 1, Serialized)
            {
            }

            Method (PAT1, 1, Serialized)
            {
            }

            Name (GTSH, 0x14)
            Name (LSTM, Zero)
            Method (_DTI, 1, NotSerialized)  // _DTI: Device Temperature Indication
            {
                LSTM = Arg0
                Notify (\_SB.PC00.LPCB.EC0.SEN2, 0x91) // Device-Specific
            }

            Method (_NTT, 0, NotSerialized)  // _NTT: Notification Temperature Threshold
            {
                Return (0x0ADE)
            }

            Name (S2AC, 0x3C)
            Name (S2A1, 0x32)
            Name (S2A2, 0x28)
            Name (S2PV, 0x41)
            Name (S2CC, 0x50)
            Name (S2C3, 0x46)
            Name (S2HP, 0x4B)
            Name (SSP2, Zero)
            Method (_TSP, 0, Serialized)  // _TSP: Thermal Sampling Period
            {
                Return (SSP2) /* \_SB_.PC00.LPCB.EC0_.SEN2.SSP2 */
            }

            Method (_AC0, 0, Serialized)  // _ACx: Active Cooling, x=0-9
            {
                Local1 = \_SB.IETM.CTOK (S2AC)
                If ((LSTM >= Local1))
                {
                    Return ((Local1 - 0x14))
                }
                Else
                {
                    Return (Local1)
                }
            }

            Method (_AC1, 0, Serialized)  // _ACx: Active Cooling, x=0-9
            {
                Return (\_SB.IETM.CTOK (S2A1))
            }

            Method (_AC2, 0, Serialized)  // _ACx: Active Cooling, x=0-9
            {
                Return (\_SB.IETM.CTOK (S2A2))
            }

            Method (_PSV, 0, Serialized)  // _PSV: Passive Temperature
            {
                Return (\_SB.IETM.CTOK (S2PV))
            }

            Method (_CRT, 0, Serialized)  // _CRT: Critical Temperature
            {
                Return (\_SB.IETM.CTOK (S2CC))
            }

            Method (_CR3, 0, Serialized)  // _CR3: Warm/Standby Temperature
            {
                Return (\_SB.IETM.CTOK (S2C3))
            }

            Method (_HOT, 0, Serialized)  // _HOT: Hot Temperature
            {
                Return (\_SB.IETM.CTOK (S2HP))
            }
        }
    }

    Scope (\_SB.PC00.LPCB.EC0)
    {
        Device (SEN3)
        {
            Name (_UID, "SEN3")  // _UID: Unique ID
            Method (_HID, 0, NotSerialized)  // _HID: Hardware ID
            {
                Return (\_SB.IETM.GHID (_UID))
            }

            Name (_STR, Unicode ("G751 sensor"))  // _STR: Description String
            Name (PTYP, 0x03)
            Name (CTYP, Zero)
            Name (PFLG, Zero)
            Method (_STA, 0, NotSerialized)  // _STA: Status
            {
                If ((\S3DE == One))
                {
                    Return (0x0F)
                }
                Else
                {
                    Return (Zero)
                }
            }

            Method (_TMP, 0, Serialized)  // _TMP: Temperature
            {
                If (\_SB.PC00.LPCB.EC0.ECAV ())
                {
                    Return (\_SB.IETM.CTOK (\_SB.PC00.LPCB.EC0.RR_M (0x9060)))
                }
                Else
                {
                    Return (0x0BB8)
                }
            }

            Name (PATC, 0x02)
            Method (PAT0, 1, Serialized)
            {
            }

            Method (PAT1, 1, Serialized)
            {
            }

            Name (GTSH, 0x14)
            Name (LSTM, Zero)
            Method (_DTI, 1, NotSerialized)  // _DTI: Device Temperature Indication
            {
                LSTM = Arg0
                Notify (\_SB.PC00.LPCB.EC0.SEN3, 0x91) // Device-Specific
            }

            Method (_NTT, 0, NotSerialized)  // _NTT: Notification Temperature Threshold
            {
                Return (0x0ADE)
            }

            Name (S3AC, 0x3C)
            Name (S3A1, 0x32)
            Name (S3A2, 0x28)
            Name (S3PV, 0x41)
            Name (S3CC, 0x50)
            Name (S3C3, 0x46)
            Name (S3HP, 0x4B)
            Name (SSP3, Zero)
            Method (_TSP, 0, Serialized)  // _TSP: Thermal Sampling Period
            {
                Return (SSP3) /* \_SB_.PC00.LPCB.EC0_.SEN3.SSP3 */
            }

            Method (_AC3, 0, Serialized)  // _ACx: Active Cooling, x=0-9
            {
                Local1 = \_SB.IETM.CTOK (S3AC)
                If ((LSTM >= Local1))
                {
                    Return ((Local1 - 0x14))
                }
                Else
                {
                    Return (Local1)
                }
            }

            Method (_AC4, 0, Serialized)  // _ACx: Active Cooling, x=0-9
            {
                Return (\_SB.IETM.CTOK (S3A1))
            }

            Method (_AC5, 0, Serialized)  // _ACx: Active Cooling, x=0-9
            {
                Return (\_SB.IETM.CTOK (S3A2))
            }

            Method (_PSV, 0, Serialized)  // _PSV: Passive Temperature
            {
                Return (\_SB.IETM.CTOK (S3PV))
            }

            Method (_CRT, 0, Serialized)  // _CRT: Critical Temperature
            {
                Return (\_SB.IETM.CTOK (S3CC))
            }

            Method (_CR3, 0, Serialized)  // _CR3: Warm/Standby Temperature
            {
                Return (\_SB.IETM.CTOK (S3C3))
            }

            Method (_HOT, 0, Serialized)  // _HOT: Hot Temperature
            {
                Return (\_SB.IETM.CTOK (S3HP))
            }
        }
    }

    Scope (\_SB.IETM)
    {
        Name (PTTL, 0x14)
        Name (PSVT, Package (0x05)
        {
            0x02, 
            Package (0x0C)
            {
                \_SB.PC00.TCPU, 
                \_SB.PC00.TCPU, 
                One, 
                0xC8, 
                0x0C6E, 
                0x0E, 
                0x000A0000, 
                "MIN", 
                One, 
                0x0A, 
                0x0A, 
                Zero
            }, 

            Package (0x0C)
            {
                \_SB.PC00.TCPU, 
                \_SB.PC00.LPCB.EC0.SEN1, 
                One, 
                0xC8, 
                0x0CA0, 
                0x0E, 
                0x000A0000, 
                "MIN", 
                One, 
                0x0A, 
                0x0A, 
                Zero
            }, 

            Package (0x0C)
            {
                \_SB.PC00.TCPU, 
                \_SB.PC00.LPCB.EC0.SEN2, 
                One, 
                0xC8, 
                0x0CA0, 
                0x0E, 
                0x000A0000, 
                "MIN", 
                One, 
                0x0A, 
                0x0A, 
                Zero
            }, 

            Package (0x0C)
            {
                \_SB.PC00.TCPU, 
                \_SB.PC00.LPCB.EC0.SEN3, 
                One, 
                0xC8, 
                0x0CA0, 
                0x0E, 
                0x000A0000, 
                "MIN", 
                One, 
                0x0A, 
                0x0A, 
                Zero
            }
        })
    }

    Scope (\_SB.IETM)
    {
        Method (KTOC, 1, Serialized)
        {
            If ((Arg0 > 0x0AAC))
            {
                Return (((Arg0 - 0x0AAC) / 0x0A))
            }
            Else
            {
                Return (Zero)
            }
        }

        Method (CTOK, 1, Serialized)
        {
            Return (((Arg0 * 0x0A) + 0x0AAC))
        }

        Method (C10K, 1, Serialized)
        {
            Name (TMP1, Buffer (0x10)
            {
                 0x00                                             // .
            })
            CreateByteField (TMP1, Zero, TMPL)
            CreateByteField (TMP1, One, TMPH)
            Local0 = (Arg0 + 0x0AAC)
            TMPL = (Local0 & 0xFF)
            TMPH = ((Local0 & 0xFF00) >> 0x08)
            ToInteger (TMP1, Local1)
            Return (Local1)
        }

        Method (K10C, 1, Serialized)
        {
            If ((Arg0 > 0x0AAC))
            {
                Return ((Arg0 - 0x0AAC))
            }
            Else
            {
                Return (Zero)
            }
        }
    }

    Scope (\_SB.PC00.TCPU)
    {
        Name (PFLG, Zero)
        Method (_STA, 0, NotSerialized)  // _STA: Status
        {
            If ((\SADE == One))
            {
                Return (0x0F)
            }
            Else
            {
                Return (Zero)
            }
        }

        OperationRegion (CPWR, SystemMemory, ((\_SB.PC00.MC.MHBR << 0x0F) + 0x5000), 0x1000)
        Field (CPWR, ByteAcc, NoLock, Preserve)
        {
            Offset (0x930), 
            PTDP,   15, 
            Offset (0x932), 
            PMIN,   15, 
            Offset (0x934), 
            PMAX,   15, 
            Offset (0x936), 
            TMAX,   7, 
            Offset (0x938), 
            PWRU,   4, 
            Offset (0x939), 
            EGYU,   5, 
            Offset (0x93A), 
            TIMU,   4, 
            Offset (0x958), 
            Offset (0x95C), 
            LPMS,   1, 
            CTNL,   2, 
            Offset (0x978), 
            PCTP,   8, 
            Offset (0x998), 
            RP0C,   8, 
            RP1C,   8, 
            RPNC,   8, 
            Offset (0xF3C), 
            TRAT,   8, 
            Offset (0xF40), 
            PTD1,   15, 
            Offset (0xF42), 
            TRA1,   8, 
            Offset (0xF44), 
            PMX1,   15, 
            Offset (0xF46), 
            PMN1,   15, 
            Offset (0xF48), 
            PTD2,   15, 
            Offset (0xF4A), 
            TRA2,   8, 
            Offset (0xF4C), 
            PMX2,   15, 
            Offset (0xF4E), 
            PMN2,   15, 
            Offset (0xF50), 
            CTCL,   2, 
                ,   29, 
            CLCK,   1, 
            MNTR,   8
        }

        Name (XPCC, Zero)
        Method (PPCC, 0, Serialized)
        {
            If (((XPCC == Zero) && CondRefOf (\_SB.CBMI)))
            {
                Switch (ToInteger (\_SB.CBMI))
                {
                    Case (Zero)
                    {
                        If (((\_SB.CLVL >= One) && (\_SB.CLVL <= 0x03)))
                        {
                            CPL0 ()
                            XPCC = One
                        }
                    }
                    Case (One)
                    {
                        If (((\_SB.CLVL == 0x02) || (\_SB.CLVL == 0x03)))
                        {
                            CPL1 ()
                            XPCC = One
                        }
                    }
                    Case (0x02)
                    {
                        If ((\_SB.CLVL == 0x03))
                        {
                            CPL2 ()
                            XPCC = One
                        }
                    }

                }
            }

            Return (NPCC) /* \_SB_.PC00.TCPU.NPCC */
        }

        Name (NPCC, Package (0x03)
        {
            0x02, 
            Package (0x06)
            {
                Zero, 
                0x88B8, 
                0xAFC8, 
                0x6D60, 
                0x7D00, 
                0x03E8
            }, 

            Package (0x06)
            {
                One, 
                0xDBBA, 
                0xDBBA, 
                Zero, 
                Zero, 
                0x03E8
            }
        })
        Method (CPNU, 2, Serialized)
        {
            Name (CNVT, Zero)
            Name (PPUU, Zero)
            Name (RMDR, Zero)
            If ((PWRU == Zero))
            {
                PPUU = One
            }
            Else
            {
                PPUU = (PWRU-- << 0x02)
            }

            Divide (Arg0, PPUU, RMDR, CNVT) /* \_SB_.PC00.TCPU.CPNU.CNVT */
            If ((Arg1 == Zero))
            {
                Return (CNVT) /* \_SB_.PC00.TCPU.CPNU.CNVT */
            }
            Else
            {
                CNVT *= 0x03E8
                RMDR *= 0x03E8
                RMDR /= PPUU
                CNVT += RMDR /* \_SB_.PC00.TCPU.CPNU.RMDR */
                Return (CNVT) /* \_SB_.PC00.TCPU.CPNU.CNVT */
            }
        }

        Method (CPL0, 0, NotSerialized)
        {
            \_SB.PC00.TCPU.NPCC [Zero] = 0x02
            DerefOf (\_SB.PC00.TCPU.NPCC [One]) [Zero] = Zero
            DerefOf (\_SB.PC00.TCPU.NPCC [One]) [One] = 0x7D
            DerefOf (\_SB.PC00.TCPU.NPCC [One]) [0x02] = CPNU (\_SB.PL10, One)
            DerefOf (\_SB.PC00.TCPU.NPCC [One]) [0x03] = (\_SB.PLW0 * 0x03E8)
            DerefOf (\_SB.PC00.TCPU.NPCC [One]) [0x04] = ((\_SB.PLW0 * 0x03E8
                ) + 0x0FA0)
            DerefOf (\_SB.PC00.TCPU.NPCC [One]) [0x05] = PPSZ /* External reference */
            DerefOf (\_SB.PC00.TCPU.NPCC [0x02]) [Zero] = One
            DerefOf (\_SB.PC00.TCPU.NPCC [0x02]) [One] = CPNU (\_SB.PL20, One)
            DerefOf (\_SB.PC00.TCPU.NPCC [0x02]) [0x02] = CPNU (\_SB.PL20, One)
            DerefOf (\_SB.PC00.TCPU.NPCC [0x02]) [0x03] = Zero
            DerefOf (\_SB.PC00.TCPU.NPCC [0x02]) [0x04] = Zero
            DerefOf (\_SB.PC00.TCPU.NPCC [0x02]) [0x05] = PPSZ /* External reference */
        }

        Method (CPL1, 0, NotSerialized)
        {
            \_SB.PC00.TCPU.NPCC [Zero] = 0x02
            DerefOf (\_SB.PC00.TCPU.NPCC [One]) [Zero] = Zero
            DerefOf (\_SB.PC00.TCPU.NPCC [One]) [One] = 0x7D
            DerefOf (\_SB.PC00.TCPU.NPCC [One]) [0x02] = CPNU (\_SB.PL11, One)
            DerefOf (\_SB.PC00.TCPU.NPCC [One]) [0x03] = (\_SB.PLW1 * 0x03E8)
            DerefOf (\_SB.PC00.TCPU.NPCC [One]) [0x04] = ((\_SB.PLW1 * 0x03E8
                ) + 0x0FA0)
            DerefOf (\_SB.PC00.TCPU.NPCC [One]) [0x05] = PPSZ /* External reference */
            DerefOf (\_SB.PC00.TCPU.NPCC [0x02]) [Zero] = One
            DerefOf (\_SB.PC00.TCPU.NPCC [0x02]) [One] = CPNU (\_SB.PL21, One)
            DerefOf (\_SB.PC00.TCPU.NPCC [0x02]) [0x02] = CPNU (\_SB.PL21, One)
            DerefOf (\_SB.PC00.TCPU.NPCC [0x02]) [0x03] = Zero
            DerefOf (\_SB.PC00.TCPU.NPCC [0x02]) [0x04] = Zero
            DerefOf (\_SB.PC00.TCPU.NPCC [0x02]) [0x05] = PPSZ /* External reference */
        }

        Method (CPL2, 0, NotSerialized)
        {
            \_SB.PC00.TCPU.NPCC [Zero] = 0x02
            DerefOf (\_SB.PC00.TCPU.NPCC [One]) [Zero] = Zero
            DerefOf (\_SB.PC00.TCPU.NPCC [One]) [One] = 0x7D
            DerefOf (\_SB.PC00.TCPU.NPCC [One]) [0x02] = CPNU (\_SB.PL12, One)
            DerefOf (\_SB.PC00.TCPU.NPCC [One]) [0x03] = (\_SB.PLW2 * 0x03E8)
            DerefOf (\_SB.PC00.TCPU.NPCC [One]) [0x04] = ((\_SB.PLW2 * 0x03E8
                ) + 0x0FA0)
            DerefOf (\_SB.PC00.TCPU.NPCC [One]) [0x05] = PPSZ /* External reference */
            DerefOf (\_SB.PC00.TCPU.NPCC [0x02]) [Zero] = One
            DerefOf (\_SB.PC00.TCPU.NPCC [0x02]) [One] = CPNU (\_SB.PL22, One)
            DerefOf (\_SB.PC00.TCPU.NPCC [0x02]) [0x02] = CPNU (\_SB.PL22, One)
            DerefOf (\_SB.PC00.TCPU.NPCC [0x02]) [0x03] = Zero
            DerefOf (\_SB.PC00.TCPU.NPCC [0x02]) [0x04] = Zero
            DerefOf (\_SB.PC00.TCPU.NPCC [0x02]) [0x05] = PPSZ /* External reference */
        }

        Name (LSTM, Zero)
        Name (_PPC, Zero)  // _PPC: Performance Present Capabilities
        Method (SPPC, 1, Serialized)
        {
            If (CondRefOf (\_SB.CPPC))
            {
                \_SB.CPPC = Arg0
            }

            If ((ToInteger (\TCNT) > Zero))
            {
                Notify (\_SB.PR00, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > One))
            {
                Notify (\_SB.PR01, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x02))
            {
                Notify (\_SB.PR02, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x03))
            {
                Notify (\_SB.PR03, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x04))
            {
                Notify (\_SB.PR04, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x05))
            {
                Notify (\_SB.PR05, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x06))
            {
                Notify (\_SB.PR06, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x07))
            {
                Notify (\_SB.PR07, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x08))
            {
                Notify (\_SB.PR08, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x09))
            {
                Notify (\_SB.PR09, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x0A))
            {
                Notify (\_SB.PR10, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x0B))
            {
                Notify (\_SB.PR11, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x0C))
            {
                Notify (\_SB.PR12, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x0D))
            {
                Notify (\_SB.PR13, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x0E))
            {
                Notify (\_SB.PR14, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x0F))
            {
                Notify (\_SB.PR15, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x10))
            {
                Notify (\_SB.PR16, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x11))
            {
                Notify (\_SB.PR17, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x12))
            {
                Notify (\_SB.PR18, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x13))
            {
                Notify (\_SB.PR19, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x14))
            {
                Notify (\_SB.PR20, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x15))
            {
                Notify (\_SB.PR21, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x16))
            {
                Notify (\_SB.PR22, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x17))
            {
                Notify (\_SB.PR23, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x18))
            {
                Notify (\_SB.PR24, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x19))
            {
                Notify (\_SB.PR25, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x1A))
            {
                Notify (\_SB.PR26, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x1B))
            {
                Notify (\_SB.PR27, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x1C))
            {
                Notify (\_SB.PR28, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x1D))
            {
                Notify (\_SB.PR29, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x1E))
            {
                Notify (\_SB.PR30, 0x80) // Status Change
            }

            If ((ToInteger (\TCNT) > 0x1F))
            {
                Notify (\_SB.PR31, 0x80) // Status Change
            }
        }

        Method (SPUR, 1, NotSerialized)
        {
            If ((Arg0 <= \TCNT))
            {
                If ((\_SB.PAGD._STA () == 0x0F))
                {
                    \_SB.PAGD._PUR [One] = Arg0
                    Notify (\_SB.PAGD, 0x80) // Status Change
                }
            }
        }

        Method (PCCC, 0, Serialized)
        {
            PCCX [Zero] = One
            Switch (ToInteger (CPNU (PTDP, Zero)))
            {
                Case (0x39)
                {
                    DerefOf (PCCX [One]) [Zero] = 0xA7F8
                    DerefOf (PCCX [One]) [One] = 0x00017318
                }
                Case (0x2F)
                {
                    DerefOf (PCCX [One]) [Zero] = 0x9858
                    DerefOf (PCCX [One]) [One] = 0x00014C08
                }
                Case (0x25)
                {
                    DerefOf (PCCX [One]) [Zero] = 0x7148
                    DerefOf (PCCX [One]) [One] = 0xD6D8
                }
                Case (0x19)
                {
                    DerefOf (PCCX [One]) [Zero] = 0x3E80
                    DerefOf (PCCX [One]) [One] = 0x7D00
                }
                Case (0x0F)
                {
                    DerefOf (PCCX [One]) [Zero] = 0x36B0
                    DerefOf (PCCX [One]) [One] = 0x7D00
                }
                Case (0x0B)
                {
                    DerefOf (PCCX [One]) [Zero] = 0x36B0
                    DerefOf (PCCX [One]) [One] = 0x61A8
                }
                Default
                {
                    DerefOf (PCCX [One]) [Zero] = 0xFF
                    DerefOf (PCCX [One]) [One] = 0xFF
                }

            }

            Return (PCCX) /* \_SB_.PC00.TCPU.PCCX */
        }

        Name (PCCX, Package (0x02)
        {
            0x80000000, 
            Package (0x02)
            {
                0x80000000, 
                0x80000000
            }
        })
        Name (KEFF, Package (0x1E)
        {
            Package (0x02)
            {
                0x01BC, 
                Zero
            }, 

            Package (0x02)
            {
                0x01CF, 
                0x27
            }, 

            Package (0x02)
            {
                0x01E1, 
                0x4B
            }, 

            Package (0x02)
            {
                0x01F3, 
                0x6C
            }, 

            Package (0x02)
            {
                0x0206, 
                0x8B
            }, 

            Package (0x02)
            {
                0x0218, 
                0xA8
            }, 

            Package (0x02)
            {
                0x022A, 
                0xC3
            }, 

            Package (0x02)
            {
                0x023D, 
                0xDD
            }, 

            Package (0x02)
            {
                0x024F, 
                0xF4
            }, 

            Package (0x02)
            {
                0x0261, 
                0x010B
            }, 

            Package (0x02)
            {
                0x0274, 
                0x011F
            }, 

            Package (0x02)
            {
                0x032C, 
                0x01BD
            }, 

            Package (0x02)
            {
                0x03D7, 
                0x0227
            }, 

            Package (0x02)
            {
                0x048B, 
                0x026D
            }, 

            Package (0x02)
            {
                0x053E, 
                0x02A1
            }, 

            Package (0x02)
            {
                0x05F7, 
                0x02C6
            }, 

            Package (0x02)
            {
                0x06A8, 
                0x02E6
            }, 

            Package (0x02)
            {
                0x075D, 
                0x02FF
            }, 

            Package (0x02)
            {
                0x0818, 
                0x0311
            }, 

            Package (0x02)
            {
                0x08CF, 
                0x0322
            }, 

            Package (0x02)
            {
                0x179C, 
                0x0381
            }, 

            Package (0x02)
            {
                0x2DDC, 
                0x039C
            }, 

            Package (0x02)
            {
                0x44A8, 
                0x039E
            }, 

            Package (0x02)
            {
                0x5C35, 
                0x0397
            }, 

            Package (0x02)
            {
                0x747D, 
                0x038D
            }, 

            Package (0x02)
            {
                0x8D7F, 
                0x0382
            }, 

            Package (0x02)
            {
                0xA768, 
                0x0376
            }, 

            Package (0x02)
            {
                0xC23B, 
                0x0369
            }, 

            Package (0x02)
            {
                0xDE26, 
                0x035A
            }, 

            Package (0x02)
            {
                0xFB7C, 
                0x034A
            }
        })
        Name (CEUP, Package (0x06)
        {
            0x80000000, 
            0x80000000, 
            0x80000000, 
            0x80000000, 
            0x80000000, 
            0x80000000
        })
        Method (TMPX, 0, Serialized)
        {
            Return (\_SB.IETM.CTOK (PCTP))
        }

        Method (_DTI, 1, NotSerialized)  // _DTI: Device Temperature Indication
        {
            LSTM = Arg0
            Notify (\_SB.PC00.TCPU, 0x91) // Device-Specific
        }

        Method (_NTT, 0, NotSerialized)  // _NTT: Notification Temperature Threshold
        {
            Return (0x0ADE)
        }

        Name (PTYP, Zero)
        Method (_PSS, 0, NotSerialized)  // _PSS: Performance Supported States
        {
            If (CondRefOf (\_SB.PR00._PSS))
            {
                Return (\_SB.PR00._PSS ())
            }
            Else
            {
                Return (Package (0x02)
                {
                    Package (0x06)
                    {
                        Zero, 
                        Zero, 
                        Zero, 
                        Zero, 
                        Zero, 
                        Zero
                    }, 

                    Package (0x06)
                    {
                        Zero, 
                        Zero, 
                        Zero, 
                        Zero, 
                        Zero, 
                        Zero
                    }
                })
            }
        }

        Method (_TSS, 0, NotSerialized)  // _TSS: Throttling Supported States
        {
            If (CondRefOf (\_SB.PR00._TSS))
            {
                Return (\_SB.PR00._TSS ())
            }
            Else
            {
                Return (Package (0x01)
                {
                    Package (0x05)
                    {
                        One, 
                        Zero, 
                        Zero, 
                        Zero, 
                        Zero
                    }
                })
            }
        }

        Method (_TPC, 0, NotSerialized)  // _TPC: Throttling Present Capabilities
        {
            If (CondRefOf (\_SB.PR00._TPC))
            {
                Return (\_SB.PR00._TPC) /* External reference */
            }
            Else
            {
                Return (Zero)
            }
        }

        Method (_PTC, 0, NotSerialized)  // _PTC: Processor Throttling Control
        {
            If ((CondRefOf (\PF00) && (\PF00 != 0x80000000)))
            {
                If ((\PF00 & 0x04))
                {
                    Return (Package (0x02)
                    {
                        ResourceTemplate ()
                        {
                            Register (FFixedHW, 
                                0x00,               // Bit Width
                                0x00,               // Bit Offset
                                0x0000000000000000, // Address
                                ,)
                        }, 

                        ResourceTemplate ()
                        {
                            Register (FFixedHW, 
                                0x00,               // Bit Width
                                0x00,               // Bit Offset
                                0x0000000000000000, // Address
                                ,)
                        }
                    })
                }
                Else
                {
                    Return (Package (0x02)
                    {
                        ResourceTemplate ()
                        {
                            Register (SystemIO, 
                                0x05,               // Bit Width
                                0x00,               // Bit Offset
                                0x0000000000001810, // Address
                                ,)
                        }, 

                        ResourceTemplate ()
                        {
                            Register (SystemIO, 
                                0x05,               // Bit Width
                                0x00,               // Bit Offset
                                0x0000000000001810, // Address
                                ,)
                        }
                    })
                }
            }
            Else
            {
                Return (Package (0x02)
                {
                    ResourceTemplate ()
                    {
                        Register (FFixedHW, 
                            0x00,               // Bit Width
                            0x00,               // Bit Offset
                            0x0000000000000000, // Address
                            ,)
                    }, 

                    ResourceTemplate ()
                    {
                        Register (FFixedHW, 
                            0x00,               // Bit Width
                            0x00,               // Bit Offset
                            0x0000000000000000, // Address
                            ,)
                    }
                })
            }
        }

        Method (_TSD, 0, NotSerialized)  // _TSD: Throttling State Dependencies
        {
            If (CondRefOf (\_SB.PR00._TSD))
            {
                Return (\_SB.PR00._TSD ())
            }
            Else
            {
                Return (Package (0x01)
                {
                    Package (0x05)
                    {
                        0x05, 
                        Zero, 
                        Zero, 
                        0xFC, 
                        Zero
                    }
                })
            }
        }

        Method (_TDL, 0, NotSerialized)  // _TDL: T-State Depth Limit
        {
            If ((CondRefOf (\_SB.PR00._TSS) && CondRefOf (\_SB.CFGD)))
            {
                If ((\_SB.CFGD & 0x2000))
                {
                    Return ((SizeOf (\_SB.PR00.TSMF) - One))
                }
                Else
                {
                    Return ((SizeOf (\_SB.PR00.TSMC) - One))
                }
            }
            Else
            {
                Return (Zero)
            }
        }

        Method (_PDL, 0, NotSerialized)  // _PDL: P-state Depth Limit
        {
            If (CondRefOf (\_SB.PR00._PSS))
            {
                If ((\_SB.OSCP & 0x0400))
                {
                    Return ((SizeOf (\_SB.PR00.TPSS) - One))
                }
                Else
                {
                    Return ((SizeOf (\_SB.PR00.LPSS) - One))
                }
            }
            Else
            {
                Return (Zero)
            }
        }

        Name (TJMX, 0x6E)
        Method (_TSP, 0, Serialized)  // _TSP: Thermal Sampling Period
        {
            Return (Zero)
        }

        Method (_AC0, 0, Serialized)  // _ACx: Active Cooling, x=0-9
        {
            Local1 = \_SB.IETM.CTOK (TJMX)
            Local1 -= 0x0A
            If ((LSTM >= Local1))
            {
                Return ((Local1 - 0x14))
            }
            Else
            {
                Return (Local1)
            }
        }

        Method (_AC1, 0, Serialized)  // _ACx: Active Cooling, x=0-9
        {
            Local1 = \_SB.IETM.CTOK (TJMX)
            Local1 -= 0x1E
            If ((LSTM >= Local1))
            {
                Return ((Local1 - 0x14))
            }
            Else
            {
                Return (Local1)
            }
        }

        Method (_AC2, 0, Serialized)  // _ACx: Active Cooling, x=0-9
        {
            Local1 = \_SB.IETM.CTOK (TJMX)
            Local1 -= 0x28
            If ((LSTM >= Local1))
            {
                Return ((Local1 - 0x14))
            }
            Else
            {
                Return (Local1)
            }
        }

        Method (_AC3, 0, Serialized)  // _ACx: Active Cooling, x=0-9
        {
            Local1 = \_SB.IETM.CTOK (TJMX)
            Local1 -= 0x37
            If ((LSTM >= Local1))
            {
                Return ((Local1 - 0x14))
            }
            Else
            {
                Return (Local1)
            }
        }

        Method (_AC4, 0, Serialized)  // _ACx: Active Cooling, x=0-9
        {
            Local1 = \_SB.IETM.CTOK (TJMX)
            Local1 -= 0x46
            If ((LSTM >= Local1))
            {
                Return ((Local1 - 0x14))
            }
            Else
            {
                Return (Local1)
            }
        }

        Method (_PSV, 0, Serialized)  // _PSV: Passive Temperature
        {
            Return (\_SB.IETM.CTOK (TJMX))
        }

        Method (_CRT, 0, Serialized)  // _CRT: Critical Temperature
        {
            Return (\_SB.IETM.CTOK (TJMX))
        }

        Method (_CR3, 0, Serialized)  // _CR3: Warm/Standby Temperature
        {
            Return (\_SB.IETM.CTOK (TJMX))
        }

        Method (_HOT, 0, Serialized)  // _HOT: Hot Temperature
        {
            Return (\_SB.IETM.CTOK (TJMX))
        }

        Method (UVTH, 1, Serialized)
        {
            If (((\ECON == One) && (\_SB.PC00.LPCB.H_EC.ECAV == One)))
            {
                \_SB.PC00.LPCB.H_EC.ECWT (Arg0, RefOf (\_SB.PC00.LPCB.H_EC.UVTH))
                \_SB.PC00.LPCB.H_EC.ECMD (0x17)
            }
        }
    }

    Scope (\_SB.IETM)
    {
        Name (CTSP, Package (0x01)
        {
            ToUUID ("e145970a-e4c1-4d73-900e-c9c5a69dd067") /* Unknown UUID */
        })
    }

    Scope (\_SB.PC00.TCPU)
    {
        Method (TDPL, 0, Serialized)
        {
            Name (AAAA, Zero)
            Name (BBBB, Zero)
            Name (CCCC, Zero)
            Local0 = CTNL /* \_SB_.PC00.TCPU.CTNL */
            If (((Local0 == One) || (Local0 == 0x02)))
            {
                Local0 = \_SB.CLVL /* External reference */
            }
            Else
            {
                Return (Package (0x01)
                {
                    Zero
                })
            }

            If ((CLCK == One))
            {
                Local0 = One
            }

            AAAA = CPNU (\_SB.PL10, One)
            BBBB = CPNU (\_SB.PL11, One)
            CCCC = CPNU (\_SB.PL12, One)
            Name (TMP1, Package (0x01)
            {
                Package (0x05)
                {
                    0x80000000, 
                    0x80000000, 
                    0x80000000, 
                    0x80000000, 
                    0x80000000
                }
            })
            Name (TMP2, Package (0x02)
            {
                Package (0x05)
                {
                    0x80000000, 
                    0x80000000, 
                    0x80000000, 
                    0x80000000, 
                    0x80000000
                }, 

                Package (0x05)
                {
                    0x80000000, 
                    0x80000000, 
                    0x80000000, 
                    0x80000000, 
                    0x80000000
                }
            })
            Name (TMP3, Package (0x03)
            {
                Package (0x05)
                {
                    0x80000000, 
                    0x80000000, 
                    0x80000000, 
                    0x80000000, 
                    0x80000000
                }, 

                Package (0x05)
                {
                    0x80000000, 
                    0x80000000, 
                    0x80000000, 
                    0x80000000, 
                    0x80000000
                }, 

                Package (0x05)
                {
                    0x80000000, 
                    0x80000000, 
                    0x80000000, 
                    0x80000000, 
                    0x80000000
                }
            })
            If ((Local0 == 0x03))
            {
                If ((AAAA > BBBB))
                {
                    If ((AAAA > CCCC))
                    {
                        If ((BBBB > CCCC))
                        {
                            Local3 = Zero
                            LEV0 = Zero
                            Local4 = One
                            LEV1 = One
                            Local5 = 0x02
                            LEV2 = 0x02
                        }
                        Else
                        {
                            Local3 = Zero
                            LEV0 = Zero
                            Local5 = One
                            LEV1 = 0x02
                            Local4 = 0x02
                            LEV2 = One
                        }
                    }
                    Else
                    {
                        Local5 = Zero
                        LEV0 = 0x02
                        Local3 = One
                        LEV1 = Zero
                        Local4 = 0x02
                        LEV2 = One
                    }
                }
                ElseIf ((BBBB > CCCC))
                {
                    If ((AAAA > CCCC))
                    {
                        Local4 = Zero
                        LEV0 = One
                        Local3 = One
                        LEV1 = Zero
                        Local5 = 0x02
                        LEV2 = 0x02
                    }
                    Else
                    {
                        Local4 = Zero
                        LEV0 = One
                        Local5 = One
                        LEV1 = 0x02
                        Local3 = 0x02
                        LEV2 = Zero
                    }
                }
                Else
                {
                    Local5 = Zero
                    LEV0 = 0x02
                    Local4 = One
                    LEV1 = One
                    Local3 = 0x02
                    LEV2 = Zero
                }

                Local1 = (\_SB.TAR0 + One)
                Local2 = (Local1 * 0x64)
                DerefOf (TMP3 [Local3]) [Zero] = AAAA /* \_SB_.PC00.TCPU.TDPL.AAAA */
                DerefOf (TMP3 [Local3]) [One] = Local2
                DerefOf (TMP3 [Local3]) [0x02] = \_SB.CTC0 /* External reference */
                DerefOf (TMP3 [Local3]) [0x03] = Local1
                DerefOf (TMP3 [Local3]) [0x04] = Zero
                Local1 = (\_SB.TAR1 + One)
                Local2 = (Local1 * 0x64)
                DerefOf (TMP3 [Local4]) [Zero] = BBBB /* \_SB_.PC00.TCPU.TDPL.BBBB */
                DerefOf (TMP3 [Local4]) [One] = Local2
                DerefOf (TMP3 [Local4]) [0x02] = \_SB.CTC1 /* External reference */
                DerefOf (TMP3 [Local4]) [0x03] = Local1
                DerefOf (TMP3 [Local4]) [0x04] = Zero
                Local1 = (\_SB.TAR2 + One)
                Local2 = (Local1 * 0x64)
                DerefOf (TMP3 [Local5]) [Zero] = CCCC /* \_SB_.PC00.TCPU.TDPL.CCCC */
                DerefOf (TMP3 [Local5]) [One] = Local2
                DerefOf (TMP3 [Local5]) [0x02] = \_SB.CTC2 /* External reference */
                DerefOf (TMP3 [Local5]) [0x03] = Local1
                DerefOf (TMP3 [Local5]) [0x04] = Zero
                Return (TMP3) /* \_SB_.PC00.TCPU.TDPL.TMP3 */
            }

            If ((Local0 == 0x02))
            {
                If ((AAAA > BBBB))
                {
                    Local3 = Zero
                    Local4 = One
                    LEV0 = Zero
                    LEV1 = One
                    LEV2 = Zero
                }
                Else
                {
                    Local4 = Zero
                    Local3 = One
                    LEV0 = One
                    LEV1 = Zero
                    LEV2 = Zero
                }

                Local1 = (\_SB.TAR0 + One)
                Local2 = (Local1 * 0x64)
                DerefOf (TMP2 [Local3]) [Zero] = AAAA /* \_SB_.PC00.TCPU.TDPL.AAAA */
                DerefOf (TMP2 [Local3]) [One] = Local2
                DerefOf (TMP2 [Local3]) [0x02] = \_SB.CTC0 /* External reference */
                DerefOf (TMP2 [Local3]) [0x03] = Local1
                DerefOf (TMP2 [Local3]) [0x04] = Zero
                Local1 = (\_SB.TAR1 + One)
                Local2 = (Local1 * 0x64)
                DerefOf (TMP2 [Local4]) [Zero] = BBBB /* \_SB_.PC00.TCPU.TDPL.BBBB */
                DerefOf (TMP2 [Local4]) [One] = Local2
                DerefOf (TMP2 [Local4]) [0x02] = \_SB.CTC1 /* External reference */
                DerefOf (TMP2 [Local4]) [0x03] = Local1
                DerefOf (TMP2 [Local4]) [0x04] = Zero
                Return (TMP2) /* \_SB_.PC00.TCPU.TDPL.TMP2 */
            }

            If ((Local0 == One))
            {
                Switch (ToInteger (\_SB.CBMI))
                {
                    Case (Zero)
                    {
                        Local1 = (\_SB.TAR0 + One)
                        Local2 = (Local1 * 0x64)
                        DerefOf (TMP1 [Zero]) [Zero] = AAAA /* \_SB_.PC00.TCPU.TDPL.AAAA */
                        DerefOf (TMP1 [Zero]) [One] = Local2
                        DerefOf (TMP1 [Zero]) [0x02] = \_SB.CTC0 /* External reference */
                        DerefOf (TMP1 [Zero]) [0x03] = Local1
                        DerefOf (TMP1 [Zero]) [0x04] = Zero
                        LEV0 = Zero
                        LEV1 = Zero
                        LEV2 = Zero
                    }
                    Case (One)
                    {
                        Local1 = (\_SB.TAR1 + One)
                        Local2 = (Local1 * 0x64)
                        DerefOf (TMP1 [Zero]) [Zero] = BBBB /* \_SB_.PC00.TCPU.TDPL.BBBB */
                        DerefOf (TMP1 [Zero]) [One] = Local2
                        DerefOf (TMP1 [Zero]) [0x02] = \_SB.CTC1 /* External reference */
                        DerefOf (TMP1 [Zero]) [0x03] = Local1
                        DerefOf (TMP1 [Zero]) [0x04] = Zero
                        LEV0 = One
                        LEV1 = One
                        LEV2 = One
                    }
                    Case (0x02)
                    {
                        Local1 = (\_SB.TAR2 + One)
                        Local2 = (Local1 * 0x64)
                        DerefOf (TMP1 [Zero]) [Zero] = CCCC /* \_SB_.PC00.TCPU.TDPL.CCCC */
                        DerefOf (TMP1 [Zero]) [One] = Local2
                        DerefOf (TMP1 [Zero]) [0x02] = \_SB.CTC2 /* External reference */
                        DerefOf (TMP1 [Zero]) [0x03] = Local1
                        DerefOf (TMP1 [Zero]) [0x04] = Zero
                        LEV0 = 0x02
                        LEV1 = 0x02
                        LEV2 = 0x02
                    }

                }

                Return (TMP1) /* \_SB_.PC00.TCPU.TDPL.TMP1 */
            }

            Return (Zero)
        }

        Name (MAXT, Zero)
        Method (TDPC, 0, NotSerialized)
        {
            Return (MAXT) /* \_SB_.PC00.TCPU.MAXT */
        }

        Name (LEV0, Zero)
        Name (LEV1, Zero)
        Name (LEV2, Zero)
        Method (STDP, 1, Serialized)
        {
            If ((Arg0 >= \_SB.CLVL))
            {
                Return (Zero)
            }

            Switch (ToInteger (Arg0))
            {
                Case (Zero)
                {
                    Local0 = LEV0 /* \_SB_.PC00.TCPU.LEV0 */
                }
                Case (One)
                {
                    Local0 = LEV1 /* \_SB_.PC00.TCPU.LEV1 */
                }
                Case (0x02)
                {
                    Local0 = LEV2 /* \_SB_.PC00.TCPU.LEV2 */
                }

            }

            Switch (ToInteger (Local0))
            {
                Case (Zero)
                {
                    CPL0 ()
                }
                Case (One)
                {
                    CPL1 ()
                }
                Case (0x02)
                {
                    CPL2 ()
                }

            }

            Notify (\_SB.PC00.TCPU, 0x83) // Device-Specific Change
        }
    }

    Scope (\_SB.IETM)
    {
        Method (GDDV, 0, Serialized)
        {
            Local0 = \_SB.PC00.LPCB.EC0.RR_M (0x9077)
            If ((Local0 == 0x45))
            {
                Return (Package (0x01)
                {
                    Buffer (0x0614)
                    {
                        /* 0000 */  0xE5, 0x1F, 0x94, 0x00, 0x00, 0x00, 0x00, 0x02,  // ........
                        /* 0008 */  0x00, 0x00, 0x00, 0x40, 0x67, 0x64, 0x64, 0x76,  // ...@gddv
                        /* 0010 */  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  // ........
                        /* 0018 */  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  // ........
                        /* 0020 */  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  // ........
                        /* 0028 */  0x00, 0x00, 0x00, 0x00, 0x4F, 0x45, 0x4D, 0x20,  // ....OEM 
                        /* 0030 */  0x45, 0x78, 0x70, 0x6F, 0x72, 0x74, 0x65, 0x64,  // Exported
                        /* 0038 */  0x20, 0x44, 0x61, 0x74, 0x61, 0x56, 0x61, 0x75,  //  DataVau
                        /* 0040 */  0x6C, 0x74, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  // lt......
                        /* 0048 */  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  // ........
                        /* 0050 */  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  // ........
                        /* 0058 */  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  // ........
                        /* 0060 */  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  // ........
                        /* 0068 */  0x00, 0x00, 0x00, 0x00, 0xC3, 0x72, 0xEC, 0x79,  // .....r.y
                        /* 0070 */  0x30, 0xA7, 0x5C, 0xD5, 0x51, 0x0B, 0xE6, 0x0A,  // 0.\.Q...
                        /* 0078 */  0xEA, 0x9D, 0x99, 0xB5, 0xB0, 0x05, 0x19, 0xE3,  // ........
                        /* 0080 */  0x5A, 0xC1, 0x74, 0x14, 0x00, 0x62, 0x65, 0xE8,  // Z.t..be.
                        /* 0088 */  0x15, 0x8C, 0xC4, 0xA6, 0x80, 0x05, 0x00, 0x00,  // ........
                        /* 0090 */  0x52, 0x45, 0x50, 0x4F, 0x5D, 0x00, 0x00, 0x00,  // REPO]...
                        /* 0098 */  0x01, 0x17, 0x4C, 0x00, 0x00, 0x00, 0x00, 0x00,  // ..L.....
                        /* 00A0 */  0x00, 0x00, 0x72, 0x87, 0xCD, 0xFF, 0x6D, 0x24,  // ..r...m$
                        /* 00A8 */  0x47, 0xDB, 0x3D, 0x24, 0x92, 0xB4, 0x16, 0x6F,  // G.=$...o
                        /* 00B0 */  0x45, 0xD8, 0xC3, 0xF5, 0x66, 0x14, 0x9F, 0x22,  // E...f.."
                        /* 00B8 */  0xD7, 0xF7, 0xDE, 0x67, 0x90, 0x9A, 0xA2, 0x0D,  // ...g....
                        /* 00C0 */  0x39, 0x25, 0xAD, 0xC3, 0x1A, 0xAD, 0x52, 0x0B,  // 9%....R.
                        /* 00C8 */  0x75, 0x38, 0xE1, 0xA4, 0x14, 0x41, 0x96, 0x65,  // u8...A.e
                        /* 00D0 */  0x43, 0x06, 0x33, 0xB0, 0x5A, 0x9D, 0x89, 0x43,  // C.3.Z..C
                        /* 00D8 */  0xEB, 0x50, 0x3D, 0x38, 0x21, 0x01, 0x3D, 0x51,  // .P=8!.=Q
                        /* 00E0 */  0xE6, 0x5D, 0xE6, 0x83, 0xB5, 0xFB, 0xE6, 0xEF,  // .]......
                        /* 00E8 */  0x85, 0x3F, 0x52, 0xE8, 0x18, 0x5D, 0xB9, 0x11,  // .?R..]..
                        /* 00F0 */  0x32, 0x8C, 0x93, 0xD9, 0x39, 0x86, 0xB3, 0x33,  // 2...9..3
                        /* 00F8 */  0x21, 0x4B, 0x09, 0xAC, 0x77, 0xE0, 0x59, 0x49,  // !K..w.YI
                        /* 0100 */  0x25, 0x59, 0x12, 0x43, 0x1A, 0x91, 0xA9, 0x27,  // %Y.C...'
                        /* 0108 */  0xD4, 0xE8, 0xD0, 0x25, 0x32, 0x8E, 0x62, 0x2A,  // ...%2.b*
                        /* 0110 */  0xDE, 0x57, 0xC1, 0x51, 0x57, 0xA7, 0x26, 0x21,  // .W.QW.&!
                        /* 0118 */  0xF7, 0x6D, 0xFA, 0xCA, 0x37, 0x73, 0xD4, 0x83,  // .m..7s..
                        /* 0120 */  0xF4, 0x51, 0xEA, 0x27, 0x86, 0xD2, 0x09, 0x07,  // .Q.'....
                        /* 0128 */  0xAF, 0x8E, 0xE7, 0xA5, 0xE7, 0xBB, 0x3D, 0xE0,  // ......=.
                        /* 0130 */  0x47, 0xF8, 0x06, 0xA8, 0xBE, 0x88, 0x9D, 0xA3,  // G.......
                        /* 0138 */  0x3F, 0x49, 0xE1, 0x7C, 0xF4, 0xAA, 0x46, 0xA5,  // ?I.|..F.
                        /* 0140 */  0x46, 0x46, 0x1D, 0x44, 0x86, 0x1F, 0x84, 0x6D,  // FF.D...m
                        /* 0148 */  0xD1, 0x06, 0x15, 0xC3, 0x92, 0xC3, 0x19, 0xFA,  // ........
                        /* 0150 */  0x11, 0x4A, 0x8B, 0x81, 0xC7, 0x9F, 0x8B, 0x43,  // .J.....C
                        /* 0158 */  0xE7, 0x3B, 0x97, 0xFF, 0xBA, 0x3C, 0x7F, 0x56,  // .;...<.V
                        /* 0160 */  0x5F, 0x88, 0x98, 0x01, 0xE6, 0xC1, 0x7D, 0xDD,  // _.....}.
                        /* 0168 */  0x7B, 0xB1, 0xC4, 0xF3, 0xC1, 0xF0, 0x0E, 0xD6,  // {.......
                        /* 0170 */  0x91, 0x52, 0xE2, 0xB6, 0xD6, 0x1B, 0x40, 0xBF,  // .R....@.
                        /* 0178 */  0xAE, 0x7B, 0x09, 0xD9, 0x8B, 0x8E, 0x03, 0x76,  // .{.....v
                        /* 0180 */  0x96, 0x04, 0xCB, 0x61, 0xBC, 0xE2, 0x6D, 0xBB,  // ...a..m.
                        /* 0188 */  0xCA, 0x36, 0x71, 0x65, 0x84, 0x07, 0x7F, 0x5A,  // .6qe...Z
                        /* 0190 */  0xE2, 0xCD, 0xAA, 0x4D, 0x20, 0xEA, 0x78, 0xDA,  // ...M .x.
                        /* 0198 */  0xA7, 0x83, 0x31, 0x92, 0x5E, 0x2C, 0x5A, 0x1E,  // ..1.^,Z.
                        /* 01A0 */  0x90, 0x34, 0x5D, 0x8C, 0xFD, 0xB8, 0xC0, 0x87,  // .4].....
                        /* 01A8 */  0x6A, 0x0E, 0x5B, 0x7A, 0x8D, 0xF7, 0x45, 0x59,  // j.[z..EY
                        /* 01B0 */  0x0F, 0x7A, 0x2A, 0xF5, 0xA2, 0xF3, 0xBC, 0xB4,  // .z*.....
                        /* 01B8 */  0xAC, 0xBB, 0xD2, 0x70, 0x05, 0x5B, 0x82, 0x21,  // ...p.[.!
                        /* 01C0 */  0xA8, 0x71, 0xFC, 0xD2, 0xB7, 0xC5, 0x07, 0x77,  // .q.....w
                        /* 01C8 */  0x7D, 0x29, 0x76, 0xBE, 0xC7, 0xBB, 0xEE, 0xC5,  // })v.....
                        /* 01D0 */  0x6A, 0x5B, 0x23, 0x16, 0xD4, 0x13, 0x7D, 0xF9,  // j[#...}.
                        /* 01D8 */  0xEC, 0x7C, 0x2B, 0x61, 0x02, 0x9D, 0xDC, 0x9D,  // .|+a....
                        /* 01E0 */  0xA0, 0xAC, 0x00, 0xDE, 0x0E, 0xCA, 0x40, 0x3A,  // ......@:
                        /* 01E8 */  0xA3, 0x91, 0xBE, 0x94, 0xA1, 0xA6, 0x4E, 0xB7,  // ......N.
                        /* 01F0 */  0xA5, 0x2F, 0x64, 0x26, 0x27, 0x6A, 0x14, 0xFE,  // ./d&'j..
                        /* 01F8 */  0x5A, 0x23, 0x65, 0x12, 0xBF, 0x25, 0x00, 0x9F,  // Z#e..%..
                        /* 0200 */  0x85, 0x27, 0xC4, 0x2E, 0x34, 0xC9, 0x76, 0x0C,  // .'..4.v.
                        /* 0208 */  0x9E, 0x07, 0x17, 0xA9, 0x5E, 0x2D, 0x38, 0x84,  // ....^-8.
                        /* 0210 */  0xFE, 0x8D, 0xA0, 0x61, 0x36, 0xC9, 0xEF, 0xEE,  // ...a6...
                        /* 0218 */  0xAE, 0x29, 0x2B, 0x6D, 0xEB, 0x15, 0x5E, 0x3A,  // .)+m..^:
                        /* 0220 */  0x15, 0x05, 0xF3, 0xCC, 0xED, 0x8C, 0x20, 0x36,  // ...... 6
                        /* 0228 */  0xCF, 0xF9, 0xF3, 0xF5, 0x1F, 0xF7, 0x9E, 0xE3,  // ........
                        /* 0230 */  0x0D, 0x2E, 0xF0, 0x83, 0xC9, 0xE1, 0xC9, 0xE2,  // ........
                        /* 0238 */  0xC1, 0x76, 0x41, 0x9E, 0xF7, 0xE5, 0xA2, 0xC2,  // .vA.....
                        /* 0240 */  0x19, 0xC5, 0x88, 0xA9, 0x4F, 0xA8, 0xA5, 0xAE,  // ....O...
                        /* 0248 */  0x81, 0x55, 0x6F, 0x59, 0x6E, 0x53, 0x70, 0x5B,  // .UoYnSp[
                        /* 0250 */  0x96, 0x6F, 0xB2, 0x72, 0xF0, 0xB6, 0x9D, 0x1F,  // .o.r....
                        /* 0258 */  0xA2, 0x35, 0x68, 0x14, 0x01, 0xD9, 0x00, 0x66,  // .5h....f
                        /* 0260 */  0xC7, 0x70, 0x4F, 0x61, 0x77, 0x86, 0xDE, 0x18,  // .pOaw...
                        /* 0268 */  0x37, 0x19, 0x67, 0x20, 0xAF, 0x40, 0x14, 0x16,  // 7.g .@..
                        /* 0270 */  0xE3, 0xBF, 0xA4, 0x8F, 0x66, 0x78, 0x1A, 0x97,  // ....fx..
                        /* 0278 */  0x1F, 0xCB, 0x70, 0xA7, 0x9A, 0x5B, 0x4E, 0xF7,  // ..p..[N.
                        /* 0280 */  0x3D, 0xF8, 0x46, 0x27, 0xC9, 0xB3, 0x46, 0xF1,  // =.F'..F.
                        /* 0288 */  0x1D, 0x29, 0xAD, 0xB0, 0xF4, 0x28, 0x0D, 0xA6,  // .)...(..
                        /* 0290 */  0xBC, 0x01, 0xEF, 0xDD, 0x9F, 0x94, 0x48, 0xEC,  // ......H.
                        /* 0298 */  0x68, 0xFC, 0x63, 0x7D, 0xED, 0xD0, 0xFC, 0xAE,  // h.c}....
                        /* 02A0 */  0x8E, 0x28, 0x1A, 0x42, 0x07, 0xB4, 0x43, 0xB8,  // .(.B..C.
                        /* 02A8 */  0xBF, 0x1A, 0x49, 0x82, 0x2A, 0xDC, 0x8E, 0x30,  // ..I.*..0
                        /* 02B0 */  0x06, 0xA2, 0xC3, 0x63, 0x18, 0xB7, 0xFA, 0x6E,  // ...c...n
                        /* 02B8 */  0x41, 0x82, 0xDE, 0xAD, 0x2F, 0xB8, 0x42, 0xD0,  // A.../.B.
                        /* 02C0 */  0x03, 0xE7, 0xEE, 0xE4, 0x56, 0x6C, 0x8D, 0xCD,  // ....Vl..
                        /* 02C8 */  0x92, 0x70, 0xC6, 0x2F, 0xDF, 0x3F, 0xE6, 0x7F,  // .p./.?..
                        /* 02D0 */  0x49, 0x47, 0x7A, 0x76, 0x68, 0xDA, 0x84, 0xAE,  // IGzvh...
                        /* 02D8 */  0x7B, 0x84, 0x0E, 0x28, 0xF7, 0x22, 0x45, 0x42,  // {..(."EB
                        /* 02E0 */  0x23, 0xE5, 0x5A, 0xA0, 0x29, 0xBA, 0x70, 0x8C,  // #.Z.).p.
                        /* 02E8 */  0xB6, 0xF3, 0x1D, 0x3F, 0x05, 0x8F, 0x52, 0x09,  // ...?..R.
                        /* 02F0 */  0xBA, 0x80, 0x3C, 0x97, 0xF5, 0x21, 0xF4, 0xB9,  // ..<..!..
                        /* 02F8 */  0x39, 0x29, 0xE6, 0x89, 0xD2, 0xED, 0x2F, 0xD8,  // 9)..../.
                        /* 0300 */  0x85, 0x8B, 0xD1, 0x0D, 0xE1, 0x43, 0x75, 0x6E,  // .....Cun
                        /* 0308 */  0xBF, 0x05, 0xBD, 0xD5, 0x09, 0x0C, 0xE1, 0xAC,  // ........
                        /* 0310 */  0x5C, 0x66, 0x34, 0x54, 0x4E, 0x3D, 0x25, 0x5B,  // \f4TN=%[
                        /* 0318 */  0x7E, 0x22, 0x07, 0xD0, 0x8E, 0xD9, 0x4D, 0x70,  // ~"....Mp
                        /* 0320 */  0x8E, 0xD2, 0xA3, 0x2D, 0x5F, 0xE7, 0xB6, 0x26,  // ...-_..&
                        /* 0328 */  0x2E, 0x4D, 0x6F, 0x01, 0x30, 0xD3, 0x14, 0x4A,  // .Mo.0..J
                        /* 0330 */  0x65, 0xBA, 0x0A, 0x12, 0xDB, 0x98, 0x61, 0xC1,  // e.....a.
                        /* 0338 */  0xD8, 0x73, 0x3B, 0xE1, 0x26, 0xCF, 0x56, 0x86,  // .s;.&.V.
                        /* 0340 */  0xC9, 0xE8, 0x4F, 0xB3, 0xBD, 0xE3, 0x56, 0x6C,  // ..O...Vl
                        /* 0348 */  0x81, 0xC2, 0x7D, 0x5C, 0xF6, 0x87, 0xFF, 0x0A,  // ..}\....
                        /* 0350 */  0x4B, 0x63, 0x35, 0xF7, 0x4C, 0x6A, 0x97, 0x15,  // Kc5.Lj..
                        /* 0358 */  0xD8, 0x44, 0x6E, 0x62, 0xD5, 0x28, 0x66, 0xCF,  // .Dnb.(f.
                        /* 0360 */  0x5E, 0x7A, 0x7A, 0xAB, 0xE0, 0x17, 0xAB, 0x5E,  // ^zz....^
                        /* 0368 */  0xB4, 0x49, 0xCF, 0x8F, 0x64, 0xED, 0xE0, 0x0D,  // .I..d...
                        /* 0370 */  0xC3, 0xDA, 0x17, 0x39, 0x08, 0x01, 0x69, 0xF1,  // ...9..i.
                        /* 0378 */  0xCD, 0x10, 0x50, 0xF0, 0x32, 0x6E, 0xED, 0x99,  // ..P.2n..
                        /* 0380 */  0x66, 0x59, 0xB9, 0xDD, 0x5A, 0xE7, 0x93, 0x19,  // fY..Z...
                        /* 0388 */  0x39, 0x56, 0xB3, 0x35, 0xE8, 0xDF, 0x21, 0x33,  // 9V.5..!3
                        /* 0390 */  0xD3, 0xB1, 0x9C, 0xD5, 0x46, 0xA4, 0xAA, 0x2F,  // ....F../
                        /* 0398 */  0x75, 0x81, 0xD1, 0x97, 0xAD, 0x11, 0xFB, 0x5C,  // u......\
                        /* 03A0 */  0xAC, 0xAC, 0x7E, 0xE2, 0xCA, 0x9A, 0x2C, 0xE3,  // ..~...,.
                        /* 03A8 */  0xF9, 0x84, 0x8E, 0xFF, 0x4F, 0xA5, 0x83, 0xE0,  // ....O...
                        /* 03B0 */  0x60, 0x52, 0xEC, 0x25, 0x78, 0xBC, 0x3F, 0xB7,  // `R.%x.?.
                        /* 03B8 */  0xB3, 0x81, 0xDB, 0x3E, 0xC3, 0x00, 0xF0, 0xA9,  // ...>....
                        /* 03C0 */  0x54, 0x16, 0x37, 0x68, 0x2C, 0xE8, 0x51, 0x87,  // T.7h,.Q.
                        /* 03C8 */  0x1B, 0x00, 0xD1, 0x8C, 0x6F, 0x0E, 0x77, 0xF2,  // ....o.w.
                        /* 03D0 */  0x7C, 0xBE, 0x7F, 0x83, 0x91, 0x9B, 0xEC, 0x35,  // |......5
                        /* 03D8 */  0x49, 0xB0, 0x9F, 0x69, 0xF3, 0x75, 0xE4, 0xCA,  // I..i.u..
                        /* 03E0 */  0xF5, 0x26, 0x83, 0x7D, 0xBC, 0x88, 0xEC, 0x5C,  // .&.}...\
                        /* 03E8 */  0x13, 0x08, 0x67, 0x78, 0x9C, 0x9C, 0xC6, 0x4C,  // ..gx...L
                        /* 03F0 */  0x51, 0xDA, 0xDF, 0x0E, 0xD0, 0x49, 0x5A, 0x07,  // Q....IZ.
                        /* 03F8 */  0x34, 0x22, 0x67, 0x99, 0x9F, 0x12, 0xC4, 0xF4,  // 4"g.....
                        /* 0400 */  0x94, 0xCF, 0x05, 0xAD, 0x74, 0x2E, 0x7F, 0x4B,  // ....t..K
                        /* 0408 */  0x1F, 0x60, 0x22, 0x07, 0xEC, 0x49, 0x4F, 0xBB,  // .`"..IO.
                        /* 0410 */  0xE4, 0x82, 0x7C, 0x1B, 0xCA, 0xA2, 0xB5, 0xD3,  // ..|.....
                        /* 0418 */  0xE6, 0x49, 0xCD, 0x60, 0x45, 0x2E, 0x5E, 0x79,  // .I.`E.^y
                        /* 0420 */  0xCB, 0xC3, 0xA0, 0x0E, 0xE7, 0xC9, 0xC2, 0x5F,  // ......._
                        /* 0428 */  0x07, 0xD0, 0x6F, 0xE3, 0x7F, 0xAF, 0x76, 0x7D,  // ..o...v}
                        /* 0430 */  0x96, 0xBF, 0x34, 0x89, 0x03, 0xF1, 0x6A, 0x8E,  // ..4...j.
                        /* 0438 */  0x38, 0x09, 0xF8, 0xD1, 0xD8, 0x04, 0x88, 0x61,  // 8......a
                        /* 0440 */  0x90, 0xD6, 0x97, 0xED, 0xC0, 0xE6, 0xAB, 0xBB,  // ........
                        /* 0448 */  0xB8, 0xAA, 0x8A, 0xE7, 0xEB, 0x82, 0x8C, 0x34,  // .......4
                        /* 0450 */  0x8D, 0xD0, 0xB6, 0xF4, 0xAB, 0xC8, 0xE3, 0xF0,  // ........
                        /* 0458 */  0xBC, 0xEF, 0xAB, 0x7A, 0xCE, 0x79, 0xD6, 0xD6,  // ...z.y..
                        /* 0460 */  0x67, 0xEF, 0xA1, 0x50, 0x57, 0xDD, 0xF6, 0xFC,  // g..PW...
                        /* 0468 */  0xE0, 0x23, 0xBE, 0xE0, 0xBB, 0xCB, 0xFB, 0x73,  // .#.....s
                        /* 0470 */  0x49, 0xDD, 0xF8, 0xD9, 0x2F, 0xF7, 0xED, 0xB9,  // I.../...
                        /* 0478 */  0x6A, 0x08, 0x7E, 0x8B, 0xE0, 0x42, 0x02, 0x19,  // j.~..B..
                        /* 0480 */  0xEB, 0xCA, 0xD7, 0xF0, 0xF9, 0x0C, 0x4F, 0xC7,  // ......O.
                        /* 0488 */  0xC4, 0xC0, 0xEE, 0x9E, 0x74, 0x9D, 0xA2, 0x4F,  // ....t..O
                        /* 0490 */  0x81, 0x4A, 0x4B, 0x0E, 0xB6, 0x01, 0xAD, 0xF6,  // .JK.....
                        /* 0498 */  0x30, 0x19, 0x36, 0x65, 0x95, 0x71, 0xC2, 0x20,  // 0.6e.q. 
                        /* 04A0 */  0xB0, 0xB4, 0xDF, 0x6B, 0xBA, 0xE0, 0xA4, 0x01,  // ...k....
                        /* 04A8 */  0x26, 0xAC, 0x4D, 0x8A, 0x7E, 0xEE, 0x61, 0xF4,  // &.M.~.a.
                        /* 04B0 */  0x96, 0xCC, 0x93, 0x46, 0x88, 0x28, 0x20, 0xC9,  // ...F.( .
                        /* 04B8 */  0xD6, 0xF6, 0x32, 0x59, 0x30, 0xDE, 0xA6, 0x40,  // ..2Y0..@
                        /* 04C0 */  0x1E, 0x89, 0x65, 0x31, 0xFE, 0x49, 0x07, 0x0C,  // ..e1.I..
                        /* 04C8 */  0x8F, 0xCF, 0x95, 0xF6, 0x64, 0x56, 0x0E, 0x3C,  // ....dV.<
                        /* 04D0 */  0x28, 0x84, 0x55, 0x26, 0x6C, 0xAA, 0xEA, 0x98,  // (.U&l...
                        /* 04D8 */  0x96, 0xE0, 0x8C, 0x7A, 0x70, 0x98, 0x9B, 0x72,  // ...zp..r
                        /* 04E0 */  0x08, 0x41, 0xE7, 0x09, 0x68, 0xEE, 0x86, 0x5F,  // .A..h.._
                        /* 04E8 */  0xFD, 0x30, 0xA0, 0x4F, 0x1B, 0x6F, 0x44, 0x46,  // .0.O.oDF
                        /* 04F0 */  0xEA, 0x50, 0x91, 0x93, 0xFD, 0x1E, 0x55, 0x7E,  // .P....U~
                        /* 04F8 */  0x06, 0x09, 0xBF, 0x40, 0x4F, 0xBF, 0x4A, 0xE0,  // ...@O.J.
                        /* 0500 */  0xF5, 0x5B, 0x7B, 0xB6, 0x72, 0x0F, 0x5D, 0xB4,  // .[{.r.].
                        /* 0508 */  0x21, 0xA7, 0xF9, 0x86, 0x89, 0xA2, 0xC0, 0xC3,  // !.......
                        /* 0510 */  0x86, 0x59, 0x91, 0x0D, 0x5D, 0x20, 0x83, 0xE8,  // .Y..] ..
                        /* 0518 */  0x05, 0x03, 0xF9, 0xAA, 0xC6, 0x9D, 0x17, 0x1E,  // ........
                        /* 0520 */  0x22, 0x2E, 0x8C, 0xF7, 0x5F, 0xD3, 0x2F, 0xDD,  // "..._./.
                        /* 0528 */  0x9A, 0x06, 0xB9, 0xF9, 0x20, 0xE4, 0xA0, 0x1A,  // .... ...
                        /* 0530 */  0xB6, 0x48, 0x6B, 0x71, 0xFF, 0xE3, 0xA5, 0x75,  // .Hkq...u
                        /* 0538 */  0x97, 0x88, 0xD1, 0x3D, 0x48, 0x6B, 0x19, 0xBE,  // ...=Hk..
                        /* 0540 */  0x97, 0xE0, 0x70, 0xA3, 0xE2, 0x86, 0x64, 0xAE,  // ..p...d.
                        /* 0548 */  0xED, 0xF5, 0x7B, 0x0E, 0x67, 0x0F, 0x65, 0x20,  // ..{.g.e 
                        /* 0550 */  0x7B, 0x19, 0x64, 0xBA, 0x9C, 0x23, 0x0D, 0x45,  // {.d..#.E
                        /* 0558 */  0xBC, 0xC6, 0x53, 0xF7, 0x5C, 0xF9, 0x4A, 0xBA,  // ..S.\.J.
                        /* 0560 */  0x9D, 0x2B, 0x70, 0x26, 0x94, 0x6F, 0xFA, 0x0B,  // .+p&.o..
                        /* 0568 */  0x83, 0x8F, 0xF3, 0xA9, 0x1B, 0xCC, 0x46, 0x7D,  // ......F}
                        /* 0570 */  0xFA, 0xFC, 0x21, 0xF4, 0x3B, 0x39, 0x50, 0x7C,  // ..!.;9P|
                        /* 0578 */  0x9C, 0x7F, 0xEC, 0xA0, 0x17, 0xC8, 0xE4, 0x71,  // .......q
                        /* 0580 */  0xF1, 0x13, 0xF6, 0x17, 0x10, 0x99, 0xCA, 0xE0,  // ........
                        /* 0588 */  0x03, 0x15, 0x30, 0xD9, 0x79, 0xC3, 0xE2, 0x54,  // ..0.y..T
                        /* 0590 */  0xB3, 0xE6, 0x81, 0xF6, 0x1B, 0x9F, 0x71, 0xE9,  // ......q.
                        /* 0598 */  0x1E, 0x55, 0x88, 0xCD, 0x79, 0x4B, 0x9F, 0xBB,  // .U..yK..
                        /* 05A0 */  0xC1, 0x90, 0xB6, 0xFD, 0x73, 0x70, 0xEA, 0xAE,  // ....sp..
                        /* 05A8 */  0xEE, 0x59, 0x9E, 0xC6, 0xFF, 0x09, 0x74, 0xBB,  // .Y....t.
                        /* 05B0 */  0xA2, 0xF7, 0x52, 0x1D, 0xBB, 0x5D, 0x20, 0x14,  // ..R..] .
                        /* 05B8 */  0x73, 0x40, 0x4F, 0xA0, 0x66, 0x79, 0x01, 0xE0,  // s@O.fy..
                        /* 05C0 */  0xD1, 0xAA, 0x7D, 0xCE, 0x8B, 0xAC, 0xFC, 0x82,  // ..}.....
                        /* 05C8 */  0xBC, 0x38, 0x10, 0x7F, 0xDB, 0x29, 0xC5, 0xD5,  // .8...)..
                        /* 05D0 */  0x6D, 0xA4, 0xAA, 0x3F, 0xF6, 0x18, 0x49, 0x00,  // m..?..I.
                        /* 05D8 */  0xCF, 0x0B, 0x6E, 0x72, 0x94, 0x3E, 0x60, 0xEF,  // ..nr.>`.
                        /* 05E0 */  0xDD, 0xC3, 0xA5, 0xB8, 0x17, 0xB6, 0xD6, 0x35,  // .......5
                        /* 05E8 */  0x95, 0x3F, 0x7E, 0x68, 0x84, 0x61, 0xF0, 0x6A,  // .?~h.a.j
                        /* 05F0 */  0x1E, 0x11, 0xC3, 0x02, 0x49, 0x7B, 0xFE, 0xD7,  // ....I{..
                        /* 05F8 */  0xE8, 0x1C, 0x51, 0xF4, 0x66, 0xEB, 0x43, 0xE1,  // ..Q.f.C.
                        /* 0600 */  0x13, 0x5C, 0x54, 0x88, 0xD0, 0x84, 0x7C, 0x09,  // .\T...|.
                        /* 0608 */  0xB4, 0xAC, 0x0D, 0x62, 0x91, 0xE5, 0xB8, 0xCF,  // ...b....
                        /* 0610 */  0x51, 0xB4, 0xBA, 0x00                           // Q...
                    }
                })
            }

            If ((Local0 == 0x28))
            {
                Return (Package (0x01)
                {
                    Buffer (0x0605)
                    {
                        /* 0000 */  0xE5, 0x1F, 0x94, 0x00, 0x00, 0x00, 0x00, 0x02,  // ........
                        /* 0008 */  0x00, 0x00, 0x00, 0x40, 0x67, 0x64, 0x64, 0x76,  // ...@gddv
                        /* 0010 */  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  // ........
                        /* 0018 */  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  // ........
                        /* 0020 */  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  // ........
                        /* 0028 */  0x00, 0x00, 0x00, 0x00, 0x4F, 0x45, 0x4D, 0x20,  // ....OEM 
                        /* 0030 */  0x45, 0x78, 0x70, 0x6F, 0x72, 0x74, 0x65, 0x64,  // Exported
                        /* 0038 */  0x20, 0x44, 0x61, 0x74, 0x61, 0x56, 0x61, 0x75,  //  DataVau
                        /* 0040 */  0x6C, 0x74, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  // lt......
                        /* 0048 */  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  // ........
                        /* 0050 */  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  // ........
                        /* 0058 */  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  // ........
                        /* 0060 */  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  // ........
                        /* 0068 */  0x00, 0x00, 0x00, 0x00, 0x98, 0xD8, 0xBB, 0x21,  // .......!
                        /* 0070 */  0xF5, 0x0F, 0xB6, 0x6F, 0x21, 0x74, 0x1D, 0xBD,  // ...o!t..
                        /* 0078 */  0x56, 0x4E, 0xA8, 0x5E, 0xFB, 0x66, 0x0C, 0xF3,  // VN.^.f..
                        /* 0080 */  0x51, 0xD6, 0x0A, 0x95, 0xD9, 0x47, 0xEB, 0xB9,  // Q....G..
                        /* 0088 */  0xC3, 0xA1, 0x90, 0x44, 0x71, 0x05, 0x00, 0x00,  // ...Dq...
                        /* 0090 */  0x52, 0x45, 0x50, 0x4F, 0x5D, 0x00, 0x00, 0x00,  // REPO]...
                        /* 0098 */  0x01, 0xD7, 0x4B, 0x00, 0x00, 0x00, 0x00, 0x00,  // ..K.....
                        /* 00A0 */  0x00, 0x00, 0x72, 0x87, 0xCD, 0xFF, 0x6D, 0x24,  // ..r...m$
                        /* 00A8 */  0x47, 0xDB, 0x3D, 0x24, 0x92, 0xB4, 0x16, 0x6F,  // G.=$...o
                        /* 00B0 */  0x45, 0xD8, 0xC3, 0xF5, 0x66, 0x14, 0x9F, 0x22,  // E...f.."
                        /* 00B8 */  0xD7, 0xF7, 0xDE, 0x67, 0x90, 0x9A, 0xA2, 0x0D,  // ...g....
                        /* 00C0 */  0x39, 0x25, 0xAD, 0xC3, 0x1A, 0xAD, 0x52, 0x0B,  // 9%....R.
                        /* 00C8 */  0x75, 0x38, 0xE1, 0xA4, 0x14, 0x42, 0xED, 0xBB,  // u8...B..
                        /* 00D0 */  0xB2, 0xB7, 0xAD, 0xC6, 0xD7, 0xDE, 0x38, 0xA4,  // ......8.
                        /* 00D8 */  0x61, 0xD9, 0xAA, 0xF8, 0xCD, 0xFD, 0x37, 0x66,  // a.....7f
                        /* 00E0 */  0x2D, 0x59, 0x0A, 0xDA, 0x99, 0x28, 0x68, 0x3D,  // -Y...(h=
                        /* 00E8 */  0x4B, 0x41, 0x61, 0xF1, 0x7C, 0xC8, 0xC8, 0xCF,  // KAa.|...
                        /* 00F0 */  0x9D, 0xA9, 0x72, 0x6A, 0x3E, 0xE5, 0x8A, 0x48,  // ..rj>..H
                        /* 00F8 */  0xD2, 0x47, 0x9C, 0x5A, 0x76, 0xB1, 0x5B, 0x6D,  // .G.Zv.[m
                        /* 0100 */  0x83, 0x4C, 0xBC, 0x8D, 0xC2, 0xC6, 0x17, 0x04,  // .L......
                        /* 0108 */  0x4F, 0x8A, 0xA6, 0x41, 0x3B, 0x39, 0x20, 0x3B,  // O..A;9 ;
                        /* 0110 */  0xEA, 0xA3, 0x4F, 0x4D, 0x91, 0xAE, 0xD5, 0x32,  // ..OM...2
                        /* 0118 */  0xFF, 0x53, 0xE3, 0x9A, 0xB2, 0x62, 0x2C, 0x2B,  // .S...b,+
                        /* 0120 */  0x30, 0x06, 0x44, 0x9B, 0xDB, 0x1A, 0xE6, 0x98,  // 0.D.....
                        /* 0128 */  0x8A, 0x46, 0x2F, 0x6C, 0x30, 0x18, 0xE9, 0x4A,  // .F/l0..J
                        /* 0130 */  0x92, 0x92, 0x40, 0x27, 0x17, 0xDC, 0xF1, 0xD0,  // ..@'....
                        /* 0138 */  0x11, 0x0D, 0x3F, 0x57, 0xC0, 0x50, 0xFE, 0xC0,  // ..?W.P..
                        /* 0140 */  0xC7, 0xAC, 0x37, 0xE6, 0xE1, 0x41, 0x9B, 0x3C,  // ..7..A.<
                        /* 0148 */  0xFB, 0x6E, 0xFC, 0x3A, 0x21, 0x3C, 0x98, 0xA0,  // .n.:!<..
                        /* 0150 */  0x68, 0xEC, 0x06, 0x6E, 0x0C, 0xBB, 0x45, 0x76,  // h..n..Ev
                        /* 0158 */  0x3B, 0x46, 0xED, 0x01, 0x92, 0x97, 0xB0, 0x0D,  // ;F......
                        /* 0160 */  0x66, 0xFA, 0xF5, 0x2D, 0x5B, 0x50, 0xAD, 0x32,  // f..-[P.2
                        /* 0168 */  0xA7, 0xDD, 0x21, 0x78, 0xED, 0x98, 0xFE, 0x74,  // ..!x...t
                        /* 0170 */  0x81, 0x71, 0xC6, 0x6F, 0x1F, 0x89, 0x63, 0x8D,  // .q.o..c.
                        /* 0178 */  0xD2, 0x9B, 0xF1, 0x86, 0xE4, 0xAA, 0xC5, 0x86,  // ........
                        /* 0180 */  0xBC, 0x77, 0x6F, 0x8C, 0xFB, 0x7C, 0xA8, 0xBA,  // .wo..|..
                        /* 0188 */  0x4F, 0x91, 0xCD, 0x32, 0x4C, 0xE6, 0xC4, 0xC6,  // O..2L...
                        /* 0190 */  0xE5, 0x34, 0x45, 0xA0, 0xA9, 0x16, 0x34, 0xA4,  // .4E...4.
                        /* 0198 */  0x1B, 0x53, 0x0D, 0xDE, 0xDE, 0xE5, 0x1D, 0xD2,  // .S......
                        /* 01A0 */  0xD9, 0x57, 0x92, 0x14, 0x3A, 0xC7, 0x15, 0xB8,  // .W..:...
                        /* 01A8 */  0x49, 0x25, 0x15, 0x1D, 0x04, 0x1C, 0x14, 0xD0,  // I%......
                        /* 01B0 */  0xAA, 0xDB, 0x83, 0xBF, 0xB9, 0x94, 0xFA, 0xB8,  // ........
                        /* 01B8 */  0x65, 0xC9, 0x71, 0x85, 0x2C, 0x20, 0x46, 0xE7,  // e.q., F.
                        /* 01C0 */  0xA4, 0xD6, 0x74, 0xCF, 0x2A, 0x05, 0x96, 0xB8,  // ..t.*...
                        /* 01C8 */  0xFA, 0x5F, 0xC3, 0x86, 0x95, 0x49, 0xC0, 0x29,  // ._...I.)
                        /* 01D0 */  0xBB, 0x44, 0x20, 0x82, 0xC9, 0x63, 0x9F, 0x23,  // .D ..c.#
                        /* 01D8 */  0xA5, 0x4C, 0x3E, 0x19, 0x43, 0x49, 0x18, 0xD9,  // .L>.CI..
                        /* 01E0 */  0x1A, 0xC8, 0x72, 0x42, 0x64, 0xF7, 0x6F, 0x12,  // ..rBd.o.
                        /* 01E8 */  0xE1, 0x21, 0xF5, 0x65, 0xDB, 0x21, 0x11, 0x6C,  // .!.e.!.l
                        /* 01F0 */  0xFB, 0x98, 0x96, 0xB4, 0x12, 0x03, 0x0D, 0xC3,  // ........
                        /* 01F8 */  0xF3, 0xDA, 0x63, 0xCC, 0xA9, 0xA5, 0x7D, 0x3F,  // ..c...}?
                        /* 0200 */  0x07, 0xE6, 0x6F, 0xF5, 0xB1, 0xF6, 0xE4, 0xCB,  // ..o.....
                        /* 0208 */  0x1F, 0x54, 0xED, 0xC3, 0x4E, 0x97, 0x9C, 0x93,  // .T..N...
                        /* 0210 */  0x20, 0x06, 0xE4, 0x66, 0xFE, 0x05, 0x06, 0x8B,  //  ..f....
                        /* 0218 */  0x4A, 0xC8, 0x7C, 0xFD, 0xE8, 0x20, 0x27, 0xD4,  // J.|.. '.
                        /* 0220 */  0xDC, 0xB7, 0x77, 0xBA, 0x5D, 0x53, 0x7B, 0x36,  // ..w.]S{6
                        /* 0228 */  0x36, 0xB2, 0x48, 0xD1, 0xC0, 0x05, 0xD1, 0xC7,  // 6.H.....
                        /* 0230 */  0xFF, 0x82, 0xE7, 0xBF, 0xE2, 0x81, 0x66, 0xA5,  // ......f.
                        /* 0238 */  0xDD, 0x1F, 0x47, 0xFB, 0xE3, 0xF3, 0xF7, 0x6D,  // ..G....m
                        /* 0240 */  0xC7, 0x55, 0x84, 0x05, 0x0C, 0xFF, 0xB9, 0xAB,  // .U......
                        /* 0248 */  0xDB, 0x93, 0x99, 0x55, 0xD7, 0xE4, 0x29, 0x8A,  // ...U..).
                        /* 0250 */  0x22, 0xD8, 0xBA, 0x8F, 0xBF, 0xEA, 0xCE, 0x9E,  // ".......
                        /* 0258 */  0xA1, 0xBC, 0x58, 0x4A, 0x19, 0xCC, 0x41, 0x22,  // ..XJ..A"
                        /* 0260 */  0xDF, 0x43, 0xAC, 0x08, 0x31, 0x9B, 0x6F, 0xEB,  // .C..1.o.
                        /* 0268 */  0x32, 0x11, 0x9D, 0x8D, 0xDA, 0x2B, 0xD3, 0xB1,  // 2....+..
                        /* 0270 */  0x23, 0x94, 0x35, 0x13, 0x8C, 0x2A, 0x84, 0x45,  // #.5..*.E
                        /* 0278 */  0x70, 0x8C, 0x37, 0xB8, 0xA5, 0xB9, 0xEF, 0x20,  // p.7.... 
                        /* 0280 */  0x25, 0xD8, 0xED, 0x0D, 0x3A, 0x42, 0xDC, 0x11,  // %...:B..
                        /* 0288 */  0x9B, 0x88, 0x80, 0xB4, 0xB4, 0x91, 0xEF, 0x61,  // .......a
                        /* 0290 */  0x85, 0xC4, 0x49, 0xCD, 0x94, 0x15, 0xAE, 0x65,  // ..I....e
                        /* 0298 */  0x2C, 0x57, 0x41, 0xF6, 0x68, 0xD8, 0xD4, 0x2D,  // ,WA.h..-
                        /* 02A0 */  0x1E, 0xB1, 0x01, 0xAC, 0xA8, 0x91, 0xB4, 0x75,  // .......u
                        /* 02A8 */  0x37, 0x6C, 0xB4, 0xFF, 0x99, 0x09, 0xBA, 0xC4,  // 7l......
                        /* 02B0 */  0x5F, 0x46, 0xAD, 0xAC, 0x80, 0x02, 0x8D, 0xE5,  // _F......
                        /* 02B8 */  0x71, 0x34, 0x90, 0xC8, 0x59, 0x45, 0xED, 0xF4,  // q4..YE..
                        /* 02C0 */  0x03, 0xBA, 0xB9, 0x8B, 0xEA, 0x09, 0x64, 0xF8,  // ......d.
                        /* 02C8 */  0xB2, 0xA0, 0xF9, 0x2B, 0x70, 0x20, 0xA2, 0x49,  // ...+p .I
                        /* 02D0 */  0x9E, 0xB2, 0x52, 0xFE, 0x89, 0x71, 0xD8, 0x0F,  // ..R..q..
                        /* 02D8 */  0x00, 0x0F, 0x3E, 0xCA, 0xC0, 0x75, 0x27, 0xEC,  // ..>..u'.
                        /* 02E0 */  0x32, 0x1D, 0xE2, 0xF3, 0x2F, 0xAC, 0x53, 0x4A,  // 2.../.SJ
                        /* 02E8 */  0xCB, 0x84, 0x68, 0x64, 0x0D, 0xA9, 0x4F, 0xDB,  // ..hd..O.
                        /* 02F0 */  0x30, 0xAF, 0x3C, 0x4A, 0x10, 0xF4, 0xB4, 0x6F,  // 0.<J...o
                        /* 02F8 */  0xD8, 0xD0, 0x13, 0x47, 0x2F, 0x4A, 0xE1, 0xF2,  // ...G/J..
                        /* 0300 */  0xA4, 0x94, 0xC7, 0xB4, 0xED, 0xB6, 0x45, 0x2B,  // ......E+
                        /* 0308 */  0x40, 0x13, 0xB4, 0x1F, 0x66, 0xAD, 0x5B, 0x3E,  // @...f.[>
                        /* 0310 */  0xEA, 0x16, 0xB1, 0xD9, 0x6D, 0x1F, 0x1A, 0xA9,  // ....m...
                        /* 0318 */  0xAF, 0x20, 0x71, 0x04, 0x73, 0x5C, 0xA0, 0xEC,  // . q.s\..
                        /* 0320 */  0xC9, 0x30, 0xE8, 0x92, 0xE1, 0xA0, 0x4E, 0x33,  // .0....N3
                        /* 0328 */  0xAC, 0x27, 0xC3, 0x8D, 0x84, 0x14, 0x88, 0xD9,  // .'......
                        /* 0330 */  0x9B, 0xA9, 0x63, 0x1E, 0xBF, 0x7E, 0x25, 0x21,  // ..c..~%!
                        /* 0338 */  0xCC, 0xE8, 0xB3, 0xCE, 0xEF, 0x80, 0xB2, 0xC6,  // ........
                        /* 0340 */  0x2F, 0x17, 0x5F, 0xBC, 0x39, 0x2F, 0x73, 0x82,  // /._.9/s.
                        /* 0348 */  0xDC, 0x71, 0x7A, 0x40, 0xB9, 0x56, 0x86, 0x42,  // .qz@.V.B
                        /* 0350 */  0xF9, 0x35, 0x9C, 0x6B, 0x34, 0x1A, 0xF2, 0x16,  // .5.k4...
                        /* 0358 */  0x17, 0x99, 0xE1, 0xEB, 0xF3, 0x8D, 0xF0, 0x87,  // ........
                        /* 0360 */  0xF9, 0x04, 0xF4, 0x04, 0x0C, 0x93, 0xDB, 0x1C,  // ........
                        /* 0368 */  0x64, 0x99, 0x42, 0x3C, 0xBE, 0xD5, 0xE7, 0xCE,  // d.B<....
                        /* 0370 */  0xB5, 0x94, 0xF8, 0x02, 0xC7, 0xC0, 0x6B, 0xCC,  // ......k.
                        /* 0378 */  0x07, 0x4A, 0x56, 0x2C, 0xFC, 0x77, 0x25, 0x7B,  // .JV,.w%{
                        /* 0380 */  0x17, 0xDA, 0x17, 0xE6, 0x2C, 0x28, 0xE6, 0x26,  // ....,(.&
                        /* 0388 */  0x86, 0xEA, 0x4A, 0x34, 0xED, 0xBC, 0xD2, 0x31,  // ..J4...1
                        /* 0390 */  0x0F, 0xAC, 0x96, 0x09, 0x09, 0x5C, 0x37, 0x38,  // .....\78
                        /* 0398 */  0xE3, 0x2C, 0x30, 0x18, 0x66, 0x9C, 0x24, 0xF6,  // .,0.f.$.
                        /* 03A0 */  0x75, 0x5A, 0x19, 0x79, 0x73, 0x75, 0xED, 0x31,  // uZ.ysu.1
                        /* 03A8 */  0x84, 0xFB, 0x3F, 0xBD, 0x7C, 0x23, 0xF3, 0xFD,  // ..?.|#..
                        /* 03B0 */  0xBD, 0x58, 0xC7, 0x11, 0x84, 0xC0, 0x67, 0x90,  // .X....g.
                        /* 03B8 */  0xD5, 0xA3, 0x32, 0x8E, 0x36, 0x35, 0x05, 0x72,  // ..2.65.r
                        /* 03C0 */  0x14, 0x48, 0x1E, 0x65, 0x27, 0x58, 0x8B, 0xA4,  // .H.e'X..
                        /* 03C8 */  0x35, 0x87, 0x3F, 0x57, 0x45, 0xC8, 0xA7, 0x4A,  // 5.?WE..J
                        /* 03D0 */  0xC0, 0xC1, 0xE2, 0x8C, 0x56, 0x27, 0xED, 0x4C,  // ....V'.L
                        /* 03D8 */  0xC1, 0xC4, 0x1A, 0x45, 0x35, 0xD8, 0x19, 0xD0,  // ...E5...
                        /* 03E0 */  0x16, 0x83, 0x9F, 0xEE, 0x4B, 0x16, 0xDC, 0x52,  // ....K..R
                        /* 03E8 */  0xC6, 0xBE, 0xCF, 0x61, 0xBC, 0x5C, 0x37, 0xE5,  // ...a.\7.
                        /* 03F0 */  0xA7, 0x03, 0x7D, 0x16, 0x6F, 0x4E, 0x38, 0x68,  // ..}.oN8h
                        /* 03F8 */  0x5B, 0xCF, 0xDE, 0x9D, 0x0A, 0x9F, 0x7B, 0x10,  // [.....{.
                        /* 0400 */  0xDA, 0xA2, 0xAD, 0x60, 0xC2, 0x33, 0xB9, 0x3C,  // ...`.3.<
                        /* 0408 */  0xE6, 0x62, 0x5D, 0x5E, 0x0B, 0xCC, 0x63, 0x7F,  // .b]^..c.
                        /* 0410 */  0x51, 0x8F, 0xFB, 0x79, 0x3C, 0xF6, 0x23, 0x87,  // Q..y<.#.
                        /* 0418 */  0x54, 0x21, 0xEC, 0x38, 0x96, 0x9C, 0xB8, 0x3C,  // T!.8...<
                        /* 0420 */  0xD2, 0x4D, 0xF9, 0x39, 0x2B, 0x55, 0xC7, 0x42,  // .M.9+U.B
                        /* 0428 */  0xE8, 0xA1, 0xEA, 0xC1, 0x17, 0x02, 0xCE, 0x26,  // .......&
                        /* 0430 */  0x80, 0xA7, 0x98, 0x84, 0xF8, 0xE2, 0xE5, 0x90,  // ........
                        /* 0438 */  0xA9, 0x89, 0x98, 0x42, 0x5F, 0x60, 0xD7, 0x99,  // ...B_`..
                        /* 0440 */  0x06, 0x99, 0x9C, 0xD9, 0x3C, 0x9C, 0x9D, 0xA2,  // ....<...
                        /* 0448 */  0xFD, 0x2A, 0x69, 0x0D, 0xDF, 0x81, 0x00, 0x0B,  // .*i.....
                        /* 0450 */  0x24, 0x7F, 0xCB, 0x4E, 0x6F, 0x79, 0x79, 0x7C,  // $..Noyy|
                        /* 0458 */  0x28, 0xB0, 0x16, 0x29, 0x7E, 0x7D, 0x6B, 0xBB,  // (..)~}k.
                        /* 0460 */  0xFF, 0xE4, 0xDE, 0x71, 0xC7, 0x4F, 0xBF, 0xD9,  // ...q.O..
                        /* 0468 */  0xDB, 0x2D, 0xAC, 0x65, 0x53, 0x7A, 0x8D, 0x93,  // .-.eSz..
                        /* 0470 */  0x91, 0x09, 0x3F, 0x16, 0xE3, 0x9F, 0xB7, 0x9E,  // ..?.....
                        /* 0478 */  0xB9, 0xB2, 0x05, 0xBF, 0x7A, 0xB4, 0xC2, 0x9A,  // ....z...
                        /* 0480 */  0xC0, 0x25, 0x1D, 0x3C, 0x16, 0x97, 0xA0, 0x99,  // .%.<....
                        /* 0488 */  0x1C, 0x21, 0x27, 0x02, 0x0B, 0xCB, 0xF4, 0xFE,  // .!'.....
                        /* 0490 */  0xC6, 0xC7, 0x02, 0x0C, 0xA7, 0xAC, 0x46, 0x6D,  // ......Fm
                        /* 0498 */  0xB9, 0x1B, 0x2D, 0x50, 0xEA, 0xA9, 0x95, 0x5F,  // ..-P..._
                        /* 04A0 */  0x56, 0xA6, 0x39, 0xA8, 0x71, 0xD1, 0x10, 0xBE,  // V.9.q...
                        /* 04A8 */  0x70, 0x0B, 0xAB, 0x72, 0x81, 0x72, 0xC6, 0x44,  // p..r.r.D
                        /* 04B0 */  0xEA, 0xF0, 0x95, 0x82, 0xA3, 0xBD, 0x77, 0x95,  // ......w.
                        /* 04B8 */  0x98, 0xBC, 0xFA, 0x31, 0x83, 0x80, 0xE1, 0xBA,  // ...1....
                        /* 04C0 */  0x5F, 0x11, 0x4F, 0x28, 0xF0, 0x02, 0xED, 0xB5,  // _.O(....
                        /* 04C8 */  0x30, 0xF8, 0x13, 0x80, 0x33, 0x87, 0xF3, 0x6A,  // 0...3..j
                        /* 04D0 */  0x6C, 0x90, 0x90, 0xAC, 0x25, 0xC5, 0xEA, 0x92,  // l...%...
                        /* 04D8 */  0xBA, 0xD3, 0xD5, 0xE9, 0x0A, 0x91, 0x10, 0xA9,  // ........
                        /* 04E0 */  0x56, 0x1F, 0xFA, 0xF6, 0x04, 0xA8, 0xE6, 0xFE,  // V.......
                        /* 04E8 */  0x51, 0x0B, 0x90, 0xE7, 0x83, 0x3F, 0xBA, 0x9D,  // Q....?..
                        /* 04F0 */  0xD3, 0x39, 0xEC, 0x72, 0x8B, 0x05, 0xEE, 0xFD,  // .9.r....
                        /* 04F8 */  0x15, 0x6A, 0xBD, 0xDE, 0x96, 0x02, 0xF3, 0x39,  // .j.....9
                        /* 0500 */  0xF1, 0xCA, 0xA7, 0x62, 0xE4, 0xA9, 0xF8, 0x56,  // ...b...V
                        /* 0508 */  0x74, 0x67, 0x57, 0x36, 0x31, 0x1E, 0x89, 0x6D,  // tgW61..m
                        /* 0510 */  0x4B, 0xFA, 0x37, 0x95, 0xC2, 0x28, 0x22, 0xF4,  // K.7..(".
                        /* 0518 */  0x56, 0xE7, 0x95, 0xD0, 0x70, 0xB8, 0x9F, 0x71,  // V...p..q
                        /* 0520 */  0xFF, 0xFF, 0x4C, 0x56, 0x9A, 0x8F, 0x96, 0x2B,  // ..LV...+
                        /* 0528 */  0xA8, 0xDE, 0xDC, 0x6C, 0xCF, 0x29, 0xD6, 0x98,  // ...l.)..
                        /* 0530 */  0xF8, 0xE4, 0x24, 0x7B, 0xDC, 0x0D, 0xE4, 0x9F,  // ..${....
                        /* 0538 */  0x79, 0x95, 0x97, 0xE4, 0xF3, 0xDC, 0x8E, 0xCF,  // y.......
                        /* 0540 */  0xC8, 0x4F, 0xB5, 0x18, 0x25, 0xC6, 0xB0, 0x05,  // .O..%...
                        /* 0548 */  0xD3, 0xD3, 0xD7, 0x49, 0xE9, 0x45, 0xD4, 0xEB,  // ...I.E..
                        /* 0550 */  0xEF, 0xD6, 0x3F, 0x6F, 0x80, 0x63, 0xE6, 0xAB,  // ..?o.c..
                        /* 0558 */  0x85, 0xB7, 0x64, 0xA2, 0xA8, 0x18, 0xB0, 0xCB,  // ..d.....
                        /* 0560 */  0x27, 0x65, 0xFE, 0xCA, 0x59, 0x2F, 0x19, 0x03,  // 'e..Y/..
                        /* 0568 */  0x52, 0x33, 0xF9, 0x0A, 0xA8, 0x1C, 0x39, 0xDE,  // R3....9.
                        /* 0570 */  0x8A, 0xA6, 0x8A, 0xC3, 0xBA, 0x08, 0x9E, 0x0F,  // ........
                        /* 0578 */  0x24, 0xB4, 0x18, 0x85, 0xF4, 0x74, 0xEF, 0xEF,  // $....t..
                        /* 0580 */  0x06, 0x78, 0xB2, 0x2B, 0x55, 0xFF, 0x47, 0xCE,  // .x.+U.G.
                        /* 0588 */  0xB7, 0xE7, 0xC6, 0xDA, 0xB6, 0x05, 0xC7, 0x9B,  // ........
                        /* 0590 */  0xEC, 0x6B, 0xFE, 0xF9, 0x43, 0xCA, 0xD5, 0xAD,  // .k..C...
                        /* 0598 */  0xF7, 0xED, 0x34, 0x0C, 0x89, 0xEE, 0x4C, 0x9F,  // ..4...L.
                        /* 05A0 */  0xA3, 0x85, 0x70, 0x0A, 0x46, 0xB1, 0xD4, 0xFA,  // ..p.F...
                        /* 05A8 */  0xBA, 0xEA, 0x69, 0xC1, 0xBC, 0x58, 0xBA, 0x6F,  // ..i..X.o
                        /* 05B0 */  0x2A, 0x03, 0xE5, 0xF8, 0xD3, 0x67, 0xA7, 0xBD,  // *....g..
                        /* 05B8 */  0x61, 0xF5, 0xB9, 0x9F, 0xD2, 0xF4, 0x30, 0xDE,  // a.....0.
                        /* 05C0 */  0xB6, 0x95, 0xBF, 0xF8, 0xF6, 0x93, 0xC2, 0x99,  // ........
                        /* 05C8 */  0x87, 0xEB, 0xDC, 0x6D, 0x3E, 0xDD, 0xE3, 0x69,  // ...m>..i
                        /* 05D0 */  0xDE, 0xC0, 0xD9, 0x22, 0x62, 0x8D, 0x1D, 0xA1,  // ..."b...
                        /* 05D8 */  0xE9, 0xEB, 0xDF, 0xC4, 0x2F, 0x70, 0xEF, 0xA1,  // ..../p..
                        /* 05E0 */  0x44, 0xF0, 0xE4, 0xC9, 0x54, 0x19, 0xD2, 0x2C,  // D...T..,
                        /* 05E8 */  0x82, 0x17, 0x66, 0x58, 0x3F, 0xAD, 0xB0, 0x70,  // ..fX?..p
                        /* 05F0 */  0xE8, 0x0E, 0x67, 0x9D, 0xC4, 0xBE, 0xD4, 0x83,  // ..g.....
                        /* 05F8 */  0xEB, 0xE9, 0x55, 0x56, 0x2D, 0xEC, 0x6C, 0x79,  // ..UV-.ly
                        /* 0600 */  0x22, 0xE5, 0x2D, 0xA3, 0x70                     // ".-.p
                    }
                })
            }

            If ((Local0 == 0x15))
            {
                Return (Package (0x01)
                {
                    Buffer (0x03A2)
                    {
                        /* 0000 */  0xE5, 0x1F, 0x94, 0x00, 0x00, 0x00, 0x00, 0x02,  // ........
                        /* 0008 */  0x00, 0x00, 0x00, 0x40, 0x67, 0x64, 0x64, 0x76,  // ...@gddv
                        /* 0010 */  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  // ........
                        /* 0018 */  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  // ........
                        /* 0020 */  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  // ........
                        /* 0028 */  0x00, 0x00, 0x00, 0x00, 0x4F, 0x45, 0x4D, 0x20,  // ....OEM 
                        /* 0030 */  0x45, 0x78, 0x70, 0x6F, 0x72, 0x74, 0x65, 0x64,  // Exported
                        /* 0038 */  0x20, 0x44, 0x61, 0x74, 0x61, 0x56, 0x61, 0x75,  //  DataVau
                        /* 0040 */  0x6C, 0x74, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  // lt......
                        /* 0048 */  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  // ........
                        /* 0050 */  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  // ........
                        /* 0058 */  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  // ........
                        /* 0060 */  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,  // ........
                        /* 0068 */  0x00, 0x00, 0x00, 0x00, 0x14, 0x70, 0x36, 0x38,  // .....p68
                        /* 0070 */  0x7F, 0x6A, 0x72, 0x7A, 0xAD, 0x33, 0xEB, 0x37,  // .jrz.3.7
                        /* 0078 */  0x9C, 0xDB, 0x25, 0x7A, 0xAE, 0x7F, 0x1C, 0x78,  // ..%z...x
                        /* 0080 */  0xF8, 0x34, 0xCC, 0xA3, 0x7C, 0x5D, 0xF7, 0xFC,  // .4..|]..
                        /* 0088 */  0xCD, 0x57, 0x78, 0x4B, 0x0E, 0x03, 0x00, 0x00,  // .WxK....
                        /* 0090 */  0x52, 0x45, 0x50, 0x4F, 0x5D, 0x00, 0x00, 0x00,  // REPO]...
                        /* 0098 */  0x01, 0x8F, 0x1E, 0x00, 0x00, 0x00, 0x00, 0x00,  // ........
                        /* 00A0 */  0x00, 0x00, 0x72, 0x87, 0xCD, 0xFF, 0x6D, 0x24,  // ..r...m$
                        /* 00A8 */  0x47, 0xDB, 0x3D, 0x24, 0x92, 0xB4, 0x16, 0x6F,  // G.=$...o
                        /* 00B0 */  0x45, 0xD8, 0xC3, 0xF5, 0x66, 0x14, 0x9F, 0x22,  // E...f.."
                        /* 00B8 */  0xD7, 0xF7, 0xDE, 0x67, 0x90, 0x9A, 0xA2, 0x0D,  // ...g....
                        /* 00C0 */  0x39, 0x25, 0xAD, 0xC3, 0x1A, 0xAD, 0x52, 0x0B,  // 9%....R.
                        /* 00C8 */  0x75, 0x38, 0xE1, 0xA4, 0x14, 0x44, 0x8C, 0x7A,  // u8...D.z
                        /* 00D0 */  0xE1, 0x6B, 0x29, 0x42, 0x87, 0x2B, 0x9A, 0xA6,  // .k)B.+..
                        /* 00D8 */  0xFC, 0xB4, 0x8B, 0xE8, 0x1F, 0xAA, 0xCA, 0x82,  // ........
                        /* 00E0 */  0xAD, 0x2C, 0x1C, 0x48, 0xA6, 0x8F, 0x89, 0x26,  // .,.H...&
                        /* 00E8 */  0x1E, 0x4C, 0x5A, 0xFF, 0xB7, 0x72, 0xD2, 0xB1,  // .LZ..r..
                        /* 00F0 */  0x4B, 0x81, 0x6A, 0x7F, 0x12, 0x07, 0xC8, 0x78,  // K.j....x
                        /* 00F8 */  0x21, 0x35, 0xD7, 0xDF, 0x47, 0x6D, 0x8F, 0xB8,  // !5..Gm..
                        /* 0100 */  0x20, 0x9F, 0x44, 0x74, 0x29, 0xA9, 0xED, 0xA2,  //  .Dt)...
                        /* 0108 */  0xF0, 0xAB, 0x5F, 0xEC, 0xD0, 0x39, 0x34, 0xE0,  // .._..94.
                        /* 0110 */  0x99, 0x05, 0xB9, 0x93, 0xC6, 0x7B, 0x51, 0x0F,  // .....{Q.
                        /* 0118 */  0x5C, 0xF4, 0x5A, 0x08, 0x83, 0x5F, 0x84, 0x1F,  // \.Z.._..
                        /* 0120 */  0x4E, 0xF3, 0xBF, 0x50, 0xB4, 0xA5, 0x95, 0x82,  // N..P....
                        /* 0128 */  0xAD, 0x65, 0xEF, 0xB7, 0x59, 0xF4, 0x71, 0xF7,  // .e..Y.q.
                        /* 0130 */  0x96, 0x90, 0x38, 0x43, 0x08, 0x4E, 0x6C, 0x80,  // ..8C.Nl.
                        /* 0138 */  0x62, 0x7C, 0x66, 0x6D, 0x2D, 0xAA, 0xDF, 0x5F,  // b|fm-.._
                        /* 0140 */  0x2E, 0xDD, 0xAF, 0x64, 0x10, 0x7C, 0x58, 0xFC,  // ...d.|X.
                        /* 0148 */  0xD7, 0x2A, 0x69, 0x90, 0x13, 0xF1, 0xBF, 0x21,  // .*i....!
                        /* 0150 */  0x6E, 0x8C, 0x46, 0x0C, 0x61, 0xD6, 0xC4, 0xB1,  // n.F.a...
                        /* 0158 */  0xFA, 0x6F, 0x63, 0x89, 0x2C, 0x6A, 0xBA, 0xCB,  // .oc.,j..
                        /* 0160 */  0x10, 0x13, 0xFA, 0x2F, 0x1A, 0x7D, 0xA9, 0x7D,  // .../.}.}
                        /* 0168 */  0x3E, 0xE8, 0x72, 0x51, 0x0F, 0x75, 0x53, 0xB2,  // >.rQ.uS.
                        /* 0170 */  0xF5, 0xA9, 0x85, 0x02, 0xDD, 0xAF, 0x4B, 0xD1,  // ......K.
                        /* 0178 */  0x69, 0xCC, 0x1B, 0x1F, 0xEB, 0xAB, 0xC8, 0x3E,  // i......>
                        /* 0180 */  0xEF, 0x94, 0xDB, 0xCF, 0xFA, 0x54, 0x43, 0x8E,  // .....TC.
                        /* 0188 */  0xC7, 0xCC, 0x7C, 0xB2, 0x82, 0x98, 0x3D, 0xE7,  // ..|...=.
                        /* 0190 */  0x23, 0x75, 0xD2, 0xCC, 0x01, 0x1A, 0xF3, 0x76,  // #u.....v
                        /* 0198 */  0xEE, 0x40, 0xFF, 0x09, 0x6C, 0x5A, 0x3C, 0x97,  // .@..lZ<.
                        /* 01A0 */  0x9E, 0x53, 0x6E, 0xF1, 0x00, 0x64, 0xBC, 0x3F,  // .Sn..d.?
                        /* 01A8 */  0x11, 0xC0, 0x31, 0x10, 0x72, 0x02, 0xC9, 0x69,  // ..1.r..i
                        /* 01B0 */  0x86, 0x37, 0xF6, 0x71, 0xE8, 0x0B, 0x2F, 0x3D,  // .7.q../=
                        /* 01B8 */  0xEF, 0xF1, 0x78, 0xD5, 0x09, 0x62, 0x2F, 0x04,  // ..x..b/.
                        /* 01C0 */  0xCC, 0xEE, 0x97, 0x0F, 0xB6, 0xCD, 0x74, 0xE5,  // ......t.
                        /* 01C8 */  0x1F, 0xFE, 0xE6, 0x85, 0xBC, 0xD9, 0x18, 0x98,  // ........
                        /* 01D0 */  0xF1, 0xE8, 0x3F, 0x45, 0x92, 0x3B, 0x80, 0x38,  // ..?E.;.8
                        /* 01D8 */  0x9D, 0x80, 0x41, 0xE3, 0xA7, 0x40, 0xD8, 0x2D,  // ..A..@.-
                        /* 01E0 */  0x2C, 0x87, 0xE3, 0xCB, 0x3D, 0x44, 0x8E, 0x4E,  // ,...=D.N
                        /* 01E8 */  0x7C, 0x97, 0x6D, 0xAA, 0x8B, 0xFD, 0x19, 0x23,  // |.m....#
                        /* 01F0 */  0xFF, 0xCD, 0x3F, 0x91, 0x17, 0x70, 0x62, 0x03,  // ..?..pb.
                        /* 01F8 */  0xE3, 0x7C, 0x97, 0x43, 0xAE, 0xB3, 0xF6, 0xD1,  // .|.C....
                        /* 0200 */  0xBA, 0x33, 0x87, 0xB1, 0x4A, 0x6B, 0xFB, 0xF4,  // .3..Jk..
                        /* 0208 */  0x0B, 0x6F, 0xC2, 0x1C, 0x8F, 0x50, 0x0F, 0x29,  // .o...P.)
                        /* 0210 */  0xF5, 0x12, 0xCD, 0xB1, 0x39, 0x31, 0xE0, 0xBE,  // ....91..
                        /* 0218 */  0xC4, 0x9F, 0x8D, 0x90, 0xB9, 0x8A, 0x68, 0x99,  // ......h.
                        /* 0220 */  0xFB, 0xDB, 0x46, 0x2B, 0xD5, 0x75, 0x62, 0xAC,  // ..F+.ub.
                        /* 0228 */  0xBF, 0x75, 0x01, 0x89, 0x32, 0x63, 0x45, 0x77,  // .u..2cEw
                        /* 0230 */  0x4B, 0x3E, 0xFB, 0xC1, 0x13, 0xF6, 0x0E, 0x89,  // K>......
                        /* 0238 */  0xA1, 0x0A, 0xFB, 0x7E, 0x72, 0x69, 0x87, 0xD1,  // ...~ri..
                        /* 0240 */  0x45, 0x32, 0x34, 0x63, 0x8E, 0x20, 0x27, 0x9F,  // E24c. '.
                        /* 0248 */  0x11, 0xCF, 0xD4, 0xBE, 0x45, 0xB2, 0xAC, 0xD3,  // ....E...
                        /* 0250 */  0xA3, 0xAB, 0x17, 0x00, 0x06, 0x53, 0x7E, 0x2B,  // .....S~+
                        /* 0258 */  0x4B, 0x70, 0x80, 0x4D, 0xC0, 0xBB, 0xA5, 0x29,  // Kp.M...)
                        /* 0260 */  0x18, 0x9D, 0xDA, 0x74, 0xF4, 0x2A, 0x24, 0x69,  // ...t.*$i
                        /* 0268 */  0xC6, 0xCA, 0xD6, 0x37, 0x39, 0x4A, 0xDC, 0x8B,  // ...79J..
                        /* 0270 */  0x46, 0x65, 0x46, 0x01, 0xE4, 0x4F, 0x05, 0x0D,  // FeF..O..
                        /* 0278 */  0x73, 0xC0, 0x1A, 0xC4, 0x15, 0x08, 0xD8, 0x37,  // s......7
                        /* 0280 */  0x7E, 0x9A, 0x36, 0x28, 0x40, 0x7E, 0x54, 0x2B,  // ~.6(@~T+
                        /* 0288 */  0x48, 0xEB, 0xA9, 0xC1, 0x27, 0x0F, 0x9B, 0x90,  // H...'...
                        /* 0290 */  0xC7, 0x0B, 0xBA, 0xBE, 0x4F, 0x63, 0xA9, 0x68,  // ....Oc.h
                        /* 0298 */  0x81, 0xCC, 0x2B, 0x54, 0xF9, 0xE6, 0x94, 0x91,  // ..+T....
                        /* 02A0 */  0xB5, 0x1E, 0xA7, 0x3C, 0x87, 0x9B, 0x30, 0xA7,  // ...<..0.
                        /* 02A8 */  0xFF, 0x12, 0xE9, 0x2D, 0x95, 0x66, 0x34, 0x03,  // ...-.f4.
                        /* 02B0 */  0xAA, 0xEB, 0x93, 0x80, 0xA6, 0x6D, 0x19, 0x63,  // .....m.c
                        /* 02B8 */  0x88, 0x7A, 0xA9, 0xA9, 0x67, 0x88, 0x3A, 0xA6,  // .z..g.:.
                        /* 02C0 */  0xFC, 0xF5, 0x5B, 0xB3, 0x08, 0xC3, 0x89, 0x69,  // ..[....i
                        /* 02C8 */  0x15, 0xEE, 0xA5, 0x06, 0xBB, 0x91, 0x1D, 0x51,  // .......Q
                        /* 02D0 */  0x19, 0x79, 0x6F, 0x6C, 0x8E, 0x4A, 0xF8, 0x8E,  // .yol.J..
                        /* 02D8 */  0xA9, 0x11, 0xCB, 0x9D, 0xA4, 0x3A, 0x72, 0xF5,  // .....:r.
                        /* 02E0 */  0xA6, 0xF4, 0xA2, 0x44, 0xFA, 0xC9, 0xE8, 0xA4,  // ...D....
                        /* 02E8 */  0x8A, 0xA8, 0xE6, 0x2A, 0x64, 0xFF, 0xEC, 0xF2,  // ...*d...
                        /* 02F0 */  0x6D, 0x14, 0x87, 0xBD, 0x3A, 0x4D, 0x88, 0xA3,  // m...:M..
                        /* 02F8 */  0x1E, 0x44, 0x98, 0xD7, 0xEB, 0x5F, 0x53, 0x84,  // .D..._S.
                        /* 0300 */  0xF1, 0xF3, 0x62, 0xF7, 0x08, 0x2D, 0x19, 0xED,  // ..b..-..
                        /* 0308 */  0x2F, 0x19, 0x62, 0x42, 0x1D, 0x9A, 0x91, 0x5F,  // /.bB..._
                        /* 0310 */  0x04, 0x6A, 0xC2, 0xBF, 0x48, 0xF3, 0x4E, 0x77,  // .j..H.Nw
                        /* 0318 */  0x6B, 0xE0, 0x51, 0x17, 0x8D, 0x88, 0x34, 0xFE,  // k.Q...4.
                        /* 0320 */  0x19, 0xAA, 0x22, 0x71, 0xD0, 0xF7, 0xED, 0x47,  // .."q...G
                        /* 0328 */  0xBF, 0xEE, 0xA7, 0x58, 0x67, 0xCC, 0x71, 0xC7,  // ...Xg.q.
                        /* 0330 */  0x1B, 0xCA, 0xAB, 0x8D, 0x4F, 0xC6, 0x58, 0x75,  // ....O.Xu
                        /* 0338 */  0xA9, 0x89, 0x6F, 0x19, 0xFF, 0xA2, 0xAF, 0xDC,  // ..o.....
                        /* 0340 */  0xB1, 0x01, 0x2D, 0xA6, 0xB7, 0xEF, 0xAE, 0x4A,  // ..-....J
                        /* 0348 */  0x73, 0x28, 0xB6, 0x4D, 0xA6, 0xB1, 0x31, 0x27,  // s(.M..1'
                        /* 0350 */  0x56, 0xB2, 0x31, 0x3D, 0x0E, 0xEA, 0x86, 0xAD,  // V.1=....
                        /* 0358 */  0xDA, 0xE6, 0xEC, 0xBB, 0x7D, 0x00, 0x29, 0xBC,  // ....}.).
                        /* 0360 */  0x90, 0xAD, 0x86, 0x33, 0x28, 0x20, 0x83, 0xC9,  // ...3( ..
                        /* 0368 */  0xB0, 0xC8, 0x6F, 0xDE, 0x7E, 0x87, 0x99, 0xBA,  // ..o.~...
                        /* 0370 */  0x95, 0x95, 0x0B, 0x24, 0xA5, 0x3E, 0x3A, 0x01,  // ...$.>:.
                        /* 0378 */  0xDD, 0xAE, 0x71, 0xF6, 0x3B, 0x0D, 0x2A, 0x21,  // ..q.;.*!
                        /* 0380 */  0xB8, 0x03, 0x85, 0xCB, 0x2E, 0x2F, 0xE2, 0xF5,  // ...../..
                        /* 0388 */  0x79, 0xC1, 0x08, 0x71, 0xCB, 0x80, 0xCF, 0x6E,  // y..q...n
                        /* 0390 */  0x2A, 0x29, 0x27, 0xF5, 0x6A, 0xE4, 0x04, 0x1D,  // *)'.j...
                        /* 0398 */  0xD2, 0xAF, 0x68, 0xFE, 0xE3, 0xDD, 0xB0, 0xB5,  // ..h.....
                        /* 03A0 */  0xED, 0x60                                       // .`
                    }
                })
            }
        }

        Method (IMOK, 1, NotSerialized)
        {
            Return (Arg0)
        }
    }
}

