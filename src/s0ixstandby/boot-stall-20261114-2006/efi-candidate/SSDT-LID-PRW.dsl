DefinitionBlock ("", "SSDT", 2, "ASUS", "LIDWAKE", 0x00000001)
{
    External (\_SB.LID, DeviceObj)

    Scope (\_SB.LID)
    {
        // The real lid switch is reported by EC0._Q81 on EC0._GPE 0x6E.
        Name (_PRW, Package (0x02)
        {
            0x6E,
            0x03
        })
    }
}
