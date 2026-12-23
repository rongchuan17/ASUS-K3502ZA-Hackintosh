DefinitionBlock ("", "SSDT", 2, "OC", "ECPRW", 0x00000000)
{
    External (_SB_.PC00.LPCB.EC0, DeviceObj)

    Scope (_SB_.PC00.LPCB.EC0)
    {
        Name (_PRW, Package (0x02)
        {
            0x6E,
            0x03
        })
    }
}
