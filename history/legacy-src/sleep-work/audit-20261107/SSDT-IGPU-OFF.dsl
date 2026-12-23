/*
 * SSDT-IGPU-OFF: hide the iGPU from macOS for the headless sleep control.
 * The DSDT GFX0 device has no _STA, so adding one here does not conflict.
 * OpenCore's picker/OpenShell still use the firmware GOP, so recovery stays
 * visible even when macOS runs headless.
 */
DefinitionBlock ("", "SSDT", 2, "OC", "IGPUOFF", 0x00000001)
{
    External (_SB_.PC00.GFX0, DeviceObj)

    Scope (\_SB.PC00.GFX0)
    {
        Method (_STA, 0, NotSerialized)
        {
            Return (Zero)
        }
    }
}
