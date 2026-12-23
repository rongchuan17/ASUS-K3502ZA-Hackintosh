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
 *     Length           0x000016FD (5885)
 *     Revision         0x02
 *     Checksum         0x8B
 *     OEM ID           "_ASUS_"
 *     OEM Table ID     "UsbCTabl"
 *     OEM Revision     0x00001000 (4096)
 *     Compiler ID      "INTL"
 *     Compiler Version 0x20200717 (538969879)
 */
DefinitionBlock ("", "SSDT", 2, "_ASUS_", "UsbCTabl", 0x00001000)
{
    External (_SB_.PC00.LPCB.EC0_.CCA1, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CCA2, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CCA3, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CCA4, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CD10, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CD11, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CD12, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CD13, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CD14, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CD15, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CD16, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CD17, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CD18, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CD19, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CD20, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CD21, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CD22, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CD23, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CD24, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CD56, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CD57, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CD58, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CD59, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CD60, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CD61, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CD62, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CD63, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CDT1, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CDT2, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CDT3, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CDT4, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CDT5, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CDT6, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CDT7, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CDT8, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CDT9, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.CMD1, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.ED10, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.ED11, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.ED12, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.ED13, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.ED14, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.ED15, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.ED16, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.ED17, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.ED18, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.ED19, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.ED20, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.EDA1, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.EDA2, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.EDA3, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.EDA4, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.EDA5, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.EDA6, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.EDA7, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.EDA8, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.EDA9, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.ESEM, UnknownObj)
    External (_SB_.PC00.LPCB.EC0_.MUEC, UnknownObj)
    External (_SB_.PC00.XHCI.RHUB, DeviceObj)
    External (TP1D, UnknownObj)
    External (TP1P, UnknownObj)
    External (TP1T, UnknownObj)
    External (TP1U, UnknownObj)
    External (TP2D, UnknownObj)
    External (TP2P, UnknownObj)
    External (TP2T, UnknownObj)
    External (TP2U, UnknownObj)
    External (TP3D, UnknownObj)
    External (TP3P, UnknownObj)
    External (TP3T, UnknownObj)
    External (TP3U, UnknownObj)
    External (TP4D, UnknownObj)
    External (TP4P, UnknownObj)
    External (TP4T, UnknownObj)
    External (TP4U, UnknownObj)
    External (TP5D, UnknownObj)
    External (TP5P, UnknownObj)
    External (TP5T, UnknownObj)
    External (TP5U, UnknownObj)
    External (TP6D, UnknownObj)
    External (TP6P, UnknownObj)
    External (TP6T, UnknownObj)
    External (TP6U, UnknownObj)
    External (TP7D, UnknownObj)
    External (TP7P, UnknownObj)
    External (TP7T, UnknownObj)
    External (TP7U, UnknownObj)
    External (TP8D, UnknownObj)
    External (TP8P, UnknownObj)
    External (TP8T, UnknownObj)
    External (TP8U, UnknownObj)
    External (TP9D, UnknownObj)
    External (TP9P, UnknownObj)
    External (TP9T, UnknownObj)
    External (TP9U, UnknownObj)
    External (TPAD, UnknownObj)
    External (TPAP, UnknownObj)
    External (TPAT, UnknownObj)
    External (TPAU, UnknownObj)
    External (TTUP, UnknownObj)
    External (UBCB, UnknownObj)
    External (UCMS, UnknownObj)
    External (UDRS, UnknownObj)
    External (USTC, UnknownObj)
    External (XDCE, UnknownObj)

    Scope (\_SB)
    {
        Device (UBTC)
        {
            Name (_HID, EisaId ("USBC000"))  // _HID: Hardware ID
            Name (_CID, EisaId ("PNP0CA0"))  // _CID: Compatible ID
            Name (_UID, Zero)  // _UID: Unique ID
            Name (_DDN, "USB Type C")  // _DDN: DOS Device Name
            Name (CRS, ResourceTemplate ()
            {
                Memory32Fixed (ReadWrite,
                    0x00000000,         // Address Base
                    0x00001000,         // Address Length
                    _Y00)
            })
            Method (_CRS, 0, Serialized)  // _CRS: Current Resource Settings
            {
                CreateDWordField (CRS, \_SB.UBTC._Y00._BAS, CBAS)  // _BAS: Base Address
                CBAS = UBCB /* External reference */
                Return (CRS) /* \_SB_.UBTC.CRS_ */
            }

            Method (_STA, 0, NotSerialized)  // _STA: Status
            {
                If ((USTC == One))
                {
                    If ((UCMS == One))
                    {
                        Return (0x0F)
                    }
                }

                Return (Zero)
            }

            Method (RUCC, 2, Serialized)
            {
                If (((Arg0 <= 0x0A) && (Arg0 >= One)))
                {
                    If ((Arg1 == One))
                    {
                        Return (\_SB.UBTC.TUPC (One, FTPT (Arg0)))
                    }
                    Else
                    {
                        Return (\_SB.UBTC.TPLD (One, FPMN (Arg0)))
                    }
                }
                ElseIf ((Arg1 == One))
                {
                    Return (\_SB.UBTC.TUPC (Zero, Zero))
                }
                Else
                {
                    Return (\_SB.UBTC.TPLD (Zero, Zero))
                }
            }

            Method (FTPT, 1, Serialized)
            {
                Switch (ToInteger (Arg0))
                {
                    Case (One)
                    {
                        Local0 = (TP1D >> One)
                        Local0 &= 0x03
                    }
                    Case (0x02)
                    {
                        Local0 = (TP2D >> One)
                        Local0 &= 0x03
                    }
                    Case (0x03)
                    {
                        Local0 = (TP3D >> One)
                        Local0 &= 0x03
                    }
                    Case (0x04)
                    {
                        Local0 = (TP4D >> One)
                        Local0 &= 0x03
                    }
                    Case (0x05)
                    {
                        Local0 = (TP5D >> One)
                        Local0 &= 0x03
                    }
                    Case (0x06)
                    {
                        Local0 = (TP6D >> One)
                        Local0 &= 0x03
                    }
                    Case (0x07)
                    {
                        Local0 = (TP7D >> One)
                        Local0 &= 0x03
                    }
                    Case (0x08)
                    {
                        Local0 = (TP8D >> One)
                        Local0 &= 0x03
                    }
                    Case (0x09)
                    {
                        Local0 = (TP9D >> One)
                        Local0 &= 0x03
                    }
                    Case (0x0A)
                    {
                        Local0 = (TPAD >> One)
                        Local0 &= 0x03
                    }
                    Default
                    {
                        Local0 = 0xFF
                    }

                }

                Switch (ToInteger (Local0))
                {
                    Case (Zero)
                    {
                        Return (0x09)
                    }
                    Case (One)
                    {
                        Return (0x09)
                    }
                    Case (0x02)
                    {
                        Return (0x09)
                    }
                    Case (0x03)
                    {
                        Return (Zero)
                    }

                }

                Return (0x09)
            }

            Method (FPMN, 1, Serialized)
            {
                Switch (ToInteger (Arg0))
                {
                    Case (One)
                    {
                        Local0 = (TP1D >> One)
                        Local0 &= 0x03
                        Local1 = (TP1D & One)
                        Local2 = TP1P /* External reference */
                        Local3 = TP1T /* External reference */
                    }
                    Case (0x02)
                    {
                        Local0 = (TP2D >> One)
                        Local0 &= 0x03
                        Local1 = (TP2D & One)
                        Local2 = TP2P /* External reference */
                        Local3 = TP2T /* External reference */
                    }
                    Case (0x03)
                    {
                        Local0 = (TP3D >> One)
                        Local0 &= 0x03
                        Local1 = (TP3D & One)
                        Local2 = TP3P /* External reference */
                        Local3 = TP3T /* External reference */
                    }
                    Case (0x04)
                    {
                        Local0 = (TP4D >> One)
                        Local0 &= 0x03
                        Local1 = (TP4D & One)
                        Local2 = TP4P /* External reference */
                        Local3 = TP4T /* External reference */
                    }
                    Case (0x05)
                    {
                        Local0 = (TP5D >> One)
                        Local0 &= 0x03
                        Local1 = (TP5D & One)
                        Local2 = TP5P /* External reference */
                        Local3 = TP5T /* External reference */
                    }
                    Case (0x06)
                    {
                        Local0 = (TP6D >> One)
                        Local0 &= 0x03
                        Local1 = (TP6D & One)
                        Local2 = TP6P /* External reference */
                        Local3 = TP6T /* External reference */
                    }
                    Case (0x07)
                    {
                        Local0 = (TP7D >> One)
                        Local0 &= 0x03
                        Local1 = (TP7D & One)
                        Local2 = TP7P /* External reference */
                        Local3 = TP7T /* External reference */
                    }
                    Case (0x08)
                    {
                        Local0 = (TP8D >> One)
                        Local0 &= 0x03
                        Local1 = (TP8D & One)
                        Local2 = TP8P /* External reference */
                        Local3 = TP8T /* External reference */
                    }
                    Case (0x09)
                    {
                        Local0 = (TP9D >> One)
                        Local0 &= 0x03
                        Local1 = (TP9D & One)
                        Local2 = TP9P /* External reference */
                        Local3 = TP9T /* External reference */
                    }
                    Case (0x0A)
                    {
                        Local0 = (TPAD >> One)
                        Local0 &= 0x03
                        Local1 = (TPAD & One)
                        Local2 = TPAP /* External reference */
                        Local3 = TPAT /* External reference */
                    }
                    Default
                    {
                        Local0 = 0xFF
                        Local1 = Zero
                        Local2 = Zero
                        Local3 = Zero
                    }

                }

                If ((Local0 == Zero))
                {
                    Return (Local2)
                }
                ElseIf (((Local0 == One) || ((Local0 == 0x02) || (Local0 == 
                    0x03))))
                {
                    If ((Local1 == One))
                    {
                        Return (Local2)
                    }
                    Else
                    {
                        Return (Local3)
                    }
                }
                Else
                {
                    Return (Zero)
                }
            }

            Method (TPLD, 2, Serialized)
            {
                Name (PCKG, Package (0x01)
                {
                    Buffer (0x10){}
                })
                CreateField (DerefOf (PCKG [Zero]), Zero, 0x07, REV)
                REV = One
                CreateField (DerefOf (PCKG [Zero]), 0x40, One, VISI)
                VISI = Arg0
                CreateField (DerefOf (PCKG [Zero]), 0x57, 0x08, GPOS)
                GPOS = Arg1
                CreateField (DerefOf (PCKG [Zero]), 0x4A, 0x04, SHAP)
                SHAP = One
                CreateField (DerefOf (PCKG [Zero]), 0x20, 0x10, WID)
                WID = 0x08
                CreateField (DerefOf (PCKG [Zero]), 0x30, 0x10, HGT)
                HGT = 0x03
                Return (PCKG) /* \_SB_.UBTC.TPLD.PCKG */
            }

            Method (TUPC, 2, Serialized)
            {
                Name (PCKG, Package (0x04)
                {
                    One, 
                    Zero, 
                    Zero, 
                    Zero
                })
                PCKG [Zero] = Arg0
                PCKG [One] = Arg1
                Return (PCKG) /* \_SB_.UBTC.TUPC.PCKG */
            }

            Method (ITCP, 1, Serialized)
            {
                Switch (ToInteger (FTPT (Arg0)))
                {
                    Case (Package (0x03)
                        {
                            0x08, 
                            0x09, 
                            0x0A
                        }

)
                    {
                        Return (One)
                    }
                    Default
                    {
                        Return (Zero)
                    }

                }
            }

            If (((TTUP >= One) && ((TP1U == One) && (ITCP (
                One) == One))))
            {
                Device (CR01)
                {
                    Name (_ADR, Zero)  // _ADR: Address
                    Method (_PLD, 0, NotSerialized)  // _PLD: Physical Location of Device
                    {
                        Return (RUCC (One, 0x02))
                    }

                    Method (_UPC, 0, NotSerialized)  // _UPC: USB Port Capabilities
                    {
                        Return (RUCC (One, One))
                    }
                }
            }

            If (((TTUP >= 0x02) && ((TP2U == One) && (ITCP (
                0x02) == One))))
            {
                Device (CR02)
                {
                    Name (_ADR, Zero)  // _ADR: Address
                    Method (_PLD, 0, NotSerialized)  // _PLD: Physical Location of Device
                    {
                        Return (RUCC (0x02, 0x02))
                    }

                    Method (_UPC, 0, NotSerialized)  // _UPC: USB Port Capabilities
                    {
                        Return (RUCC (0x02, One))
                    }
                }
            }

            If (((TTUP >= 0x03) && ((TP3U == One) && (ITCP (
                0x03) == One))))
            {
                Device (CR03)
                {
                    Name (_ADR, Zero)  // _ADR: Address
                    Method (_PLD, 0, NotSerialized)  // _PLD: Physical Location of Device
                    {
                        Return (RUCC (0x03, 0x02))
                    }

                    Method (_UPC, 0, NotSerialized)  // _UPC: USB Port Capabilities
                    {
                        Return (RUCC (0x03, One))
                    }
                }
            }

            If (((TTUP >= 0x04) && ((TP4U == One) && (ITCP (
                0x04) == One))))
            {
                Device (CR04)
                {
                    Name (_ADR, Zero)  // _ADR: Address
                    Method (_PLD, 0, NotSerialized)  // _PLD: Physical Location of Device
                    {
                        Return (RUCC (0x04, 0x02))
                    }

                    Method (_UPC, 0, NotSerialized)  // _UPC: USB Port Capabilities
                    {
                        Return (RUCC (0x04, One))
                    }
                }
            }

            If (((TTUP >= 0x05) && ((TP5U == One) && (ITCP (
                0x05) == One))))
            {
                Device (CR05)
                {
                    Name (_ADR, Zero)  // _ADR: Address
                    Method (_PLD, 0, NotSerialized)  // _PLD: Physical Location of Device
                    {
                        Return (RUCC (0x05, 0x02))
                    }

                    Method (_UPC, 0, NotSerialized)  // _UPC: USB Port Capabilities
                    {
                        Return (RUCC (0x05, One))
                    }
                }
            }

            If (((TTUP >= 0x06) && ((TP6U == One) && (ITCP (
                0x06) == One))))
            {
                Device (CR06)
                {
                    Name (_ADR, Zero)  // _ADR: Address
                    Method (_PLD, 0, NotSerialized)  // _PLD: Physical Location of Device
                    {
                        Return (RUCC (0x06, 0x02))
                    }

                    Method (_UPC, 0, NotSerialized)  // _UPC: USB Port Capabilities
                    {
                        Return (RUCC (0x06, One))
                    }
                }
            }

            If (((TTUP >= 0x07) && ((TP7U == One) && (ITCP (
                0x07) == One))))
            {
                Device (CR07)
                {
                    Name (_ADR, Zero)  // _ADR: Address
                    Method (_PLD, 0, NotSerialized)  // _PLD: Physical Location of Device
                    {
                        Return (RUCC (0x07, 0x02))
                    }

                    Method (_UPC, 0, NotSerialized)  // _UPC: USB Port Capabilities
                    {
                        Return (RUCC (0x07, One))
                    }
                }
            }

            If (((TTUP >= 0x08) && ((TP8U == One) && (ITCP (
                0x08) == One))))
            {
                Device (CR08)
                {
                    Name (_ADR, Zero)  // _ADR: Address
                    Method (_PLD, 0, NotSerialized)  // _PLD: Physical Location of Device
                    {
                        Return (RUCC (0x08, 0x02))
                    }

                    Method (_UPC, 0, NotSerialized)  // _UPC: USB Port Capabilities
                    {
                        Return (RUCC (0x08, One))
                    }
                }
            }

            If (((TTUP >= 0x09) && ((TP9U == One) && (ITCP (
                0x09) == One))))
            {
                Device (CR09)
                {
                    Name (_ADR, Zero)  // _ADR: Address
                    Method (_PLD, 0, NotSerialized)  // _PLD: Physical Location of Device
                    {
                        Return (RUCC (0x09, 0x02))
                    }

                    Method (_UPC, 0, NotSerialized)  // _UPC: USB Port Capabilities
                    {
                        Return (RUCC (0x09, One))
                    }
                }
            }

            If (((TTUP >= 0x0A) && ((TPAU == One) && (ITCP (
                0x0A) == One))))
            {
                Device (CR0A)
                {
                    Name (_ADR, Zero)  // _ADR: Address
                    Method (_PLD, 0, NotSerialized)  // _PLD: Physical Location of Device
                    {
                        Return (RUCC (0x0A, 0x02))
                    }

                    Method (_UPC, 0, NotSerialized)  // _UPC: USB Port Capabilities
                    {
                        Return (RUCC (0x0A, One))
                    }
                }
            }

            OperationRegion (USBC, SystemMemory, UBCB, 0x38)
            Field (USBC, ByteAcc, Lock, Preserve)
            {
                VER1,   8, 
                VER2,   8, 
                RSV1,   8, 
                RSV2,   8, 
                CCI0,   8, 
                CCI1,   8, 
                CCI2,   8, 
                CCI3,   8, 
                CTL0,   8, 
                CTL1,   8, 
                CTL2,   8, 
                CTL3,   8, 
                CTL4,   8, 
                CTL5,   8, 
                CTL6,   8, 
                CTL7,   8, 
                MGI0,   8, 
                MGI1,   8, 
                MGI2,   8, 
                MGI3,   8, 
                MGI4,   8, 
                MGI5,   8, 
                MGI6,   8, 
                MGI7,   8, 
                MGI8,   8, 
                MGI9,   8, 
                MGIA,   8, 
                MGIB,   8, 
                MGIC,   8, 
                MGID,   8, 
                MGIE,   8, 
                MGIF,   8, 
                MGO0,   8, 
                MGO1,   8, 
                MGO2,   8, 
                MGO3,   8, 
                MGO4,   8, 
                MGO5,   8, 
                MGO6,   8, 
                MGO7,   8, 
                MGO8,   8, 
                MGO9,   8, 
                MGOA,   8, 
                MGOB,   8, 
                MGOC,   8, 
                MGOD,   8, 
                MGOE,   8, 
                MGOF,   8
            }

            Method (_DSM, 4, Serialized)  // _DSM: Device-Specific Method
            {
                If ((Arg0 == ToUUID ("6f8398c2-7ca4-11e4-ad36-631042b5008f") /* Unknown UUID */))
                {
                    Switch (ToInteger (Arg2))
                    {
                        Case (Zero)
                        {
                            Return (Buffer (One)
                            {
                                 0x1F                                             // .
                            })
                        }
                        Case (One)
                        {
                            If ((Acquire (\_SB.PC00.LPCB.EC0.MUEC, 0xFFFF) == Zero))
                            {
                                Local0 = 0xFA
                                While ((Local0 && (0x0F & \_SB.PC00.LPCB.EC0.ESEM)))
                                {
                                    Sleep (0x02)
                                    Local0--
                                }

                                \_SB.PC00.LPCB.EC0.CDT9 = MGO0 /* \_SB_.UBTC.MGO0 */
                                \_SB.PC00.LPCB.EC0.CD10 = MGO1 /* \_SB_.UBTC.MGO1 */
                                \_SB.PC00.LPCB.EC0.CD11 = MGO2 /* \_SB_.UBTC.MGO2 */
                                \_SB.PC00.LPCB.EC0.CD12 = MGO3 /* \_SB_.UBTC.MGO3 */
                                \_SB.PC00.LPCB.EC0.CD13 = MGO4 /* \_SB_.UBTC.MGO4 */
                                \_SB.PC00.LPCB.EC0.CD14 = MGO5 /* \_SB_.UBTC.MGO5 */
                                \_SB.PC00.LPCB.EC0.CD15 = MGO6 /* \_SB_.UBTC.MGO6 */
                                \_SB.PC00.LPCB.EC0.CD16 = MGO7 /* \_SB_.UBTC.MGO7 */
                                \_SB.PC00.LPCB.EC0.CD17 = MGO8 /* \_SB_.UBTC.MGO8 */
                                \_SB.PC00.LPCB.EC0.CD18 = MGO9 /* \_SB_.UBTC.MGO9 */
                                \_SB.PC00.LPCB.EC0.CD19 = MGOA /* \_SB_.UBTC.MGOA */
                                \_SB.PC00.LPCB.EC0.CD20 = MGOB /* \_SB_.UBTC.MGOB */
                                \_SB.PC00.LPCB.EC0.CD21 = MGOC /* \_SB_.UBTC.MGOC */
                                \_SB.PC00.LPCB.EC0.CD22 = MGOD /* \_SB_.UBTC.MGOD */
                                \_SB.PC00.LPCB.EC0.CD23 = MGOE /* \_SB_.UBTC.MGOE */
                                \_SB.PC00.LPCB.EC0.CD24 = MGOF /* \_SB_.UBTC.MGOF */
                                \_SB.PC00.LPCB.EC0.CD56 = CTL0 /* \_SB_.UBTC.CTL0 */
                                \_SB.PC00.LPCB.EC0.CD57 = CTL1 /* \_SB_.UBTC.CTL1 */
                                \_SB.PC00.LPCB.EC0.CD58 = CTL2 /* \_SB_.UBTC.CTL2 */
                                \_SB.PC00.LPCB.EC0.CD59 = CTL3 /* \_SB_.UBTC.CTL3 */
                                \_SB.PC00.LPCB.EC0.CD60 = CTL4 /* \_SB_.UBTC.CTL4 */
                                \_SB.PC00.LPCB.EC0.CD61 = CTL5 /* \_SB_.UBTC.CTL5 */
                                \_SB.PC00.LPCB.EC0.CD62 = CTL6 /* \_SB_.UBTC.CTL6 */
                                \_SB.PC00.LPCB.EC0.CD63 = CTL7 /* \_SB_.UBTC.CTL7 */
                                \_SB.PC00.LPCB.EC0.CMD1 = 0xE0
                                \_SB.PC00.LPCB.EC0.ESEM = 0x0F
                                Local0 = 0x01F4
                                While ((Local0 && \_SB.PC00.LPCB.EC0.CMD1))
                                {
                                    Sleep (0x02)
                                    Local0--
                                }

                                If ((\_SB.PC00.LPCB.EC0.CMD1 == Zero))
                                {
                                    Local0 = One
                                    CCI0 = \_SB.PC00.LPCB.EC0.CCA1 /* External reference */
                                    CCI1 = \_SB.PC00.LPCB.EC0.CCA2 /* External reference */
                                    CCI2 = \_SB.PC00.LPCB.EC0.CCA3 /* External reference */
                                    CCI3 = \_SB.PC00.LPCB.EC0.CCA4 /* External reference */
                                    MGI0 = \_SB.PC00.LPCB.EC0.EDA5 /* External reference */
                                    MGI1 = \_SB.PC00.LPCB.EC0.EDA6 /* External reference */
                                    MGI2 = \_SB.PC00.LPCB.EC0.EDA7 /* External reference */
                                    MGI3 = \_SB.PC00.LPCB.EC0.EDA8 /* External reference */
                                    MGI4 = \_SB.PC00.LPCB.EC0.EDA9 /* External reference */
                                    MGI5 = \_SB.PC00.LPCB.EC0.ED10 /* External reference */
                                    MGI6 = \_SB.PC00.LPCB.EC0.ED11 /* External reference */
                                    MGI7 = \_SB.PC00.LPCB.EC0.ED12 /* External reference */
                                    MGI8 = \_SB.PC00.LPCB.EC0.ED13 /* External reference */
                                    MGI9 = \_SB.PC00.LPCB.EC0.ED14 /* External reference */
                                    MGIA = \_SB.PC00.LPCB.EC0.ED15 /* External reference */
                                    MGIB = \_SB.PC00.LPCB.EC0.ED16 /* External reference */
                                    MGIC = \_SB.PC00.LPCB.EC0.ED17 /* External reference */
                                    MGID = \_SB.PC00.LPCB.EC0.ED18 /* External reference */
                                    MGIE = \_SB.PC00.LPCB.EC0.ED19 /* External reference */
                                    MGIF = \_SB.PC00.LPCB.EC0.ED20 /* External reference */
                                }
                                Else
                                {
                                    Local0 = Ones
                                }

                                Release (\_SB.PC00.LPCB.EC0.MUEC)
                            }
                        }
                        Case (0x02)
                        {
                        }
                        Case (0x03)
                        {
                            Return (XDCE) /* External reference */
                        }
                        Case (0x04)
                        {
                            Return (UDRS) /* External reference */
                        }

                    }
                }

                Return (Buffer (One)
                {
                     0x00                                             // .
                })
            }
        }
    }
}

