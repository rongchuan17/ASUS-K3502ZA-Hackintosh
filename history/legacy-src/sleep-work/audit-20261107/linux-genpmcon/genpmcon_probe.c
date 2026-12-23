/*
 * genpmcon_probe.c — 在 Linux 写 PM1_CNT(0x1804) 的那一刻，读 GEN_PMCON_A/B。
 *
 * 目的：对比 macOS 在 SLP_EN 时刻 GEN_PMCON_A 的 bit21(MEM_SR)=1 到底是
 *       "macOS 特有" 还是 "正常"。这里在 acpi_os_write_port 的前置钩子里，
 *       每次写 PM1_CNT（SLP_TYP 0x1401 和 SLP_EN 0x3401 两次）时读一次 GEN_PMCON，
 *       打印到 dmesg（"GENPMCON ..."）。
 *
 * 寄存器（本机 K3502ZA）：
 *   PMC MMIO 基址 = 0xFE000000（PWRM，GNVS 0x42CD4B18+0x291 读出）
 *   GEN_PMCON_A = PMC + 0x1020 = 0xFE001020  （bit21 = MEM_SR 内存自刷新）
 *   GEN_PMCON_B = PMC + 0x1024 = 0xFE001024
 */
#include <linux/module.h>
#include <linux/kernel.h>
#include <linux/kprobes.h>
#include <linux/io.h>

MODULE_LICENSE("GPL");
MODULE_AUTHOR("asus-sleep-audit");

#define PMC_PAGE_PHYS   0xFE001000UL   /* page containing GEN_PMCON_A/B */
#define PMCON_A_OFF     0x20           /* GEN_PMCON_A = 0xFE001020 */
#define PMCON_B_OFF     0x24           /* GEN_PMCON_B = 0xFE001024 */
#define PM1_CNT_PORT    0x1804

static void __iomem *pmc_page;

static int pre_write_port(struct kprobe *p, struct pt_regs *regs)
{
	unsigned long port = regs->di;               /* arg1: acpi_io_address */
	unsigned int value = (unsigned int)regs->si; /* arg2: u32 */

	if (port != PM1_CNT_PORT)
		return 0;                               /* 只关心 PM1_CNT */

	if (pmc_page) {
		u32 a = readl(pmc_page + PMCON_A_OFF);
		u32 b = readl(pmc_page + PMCON_B_OFF);
		pr_info("GENPMCON PM1_CNT=0x%04x -> A=0x%08x B=0x%08x\n",
			value & 0xffff, a, b);
	} else {
		pr_info("GENPMCON PM1_CNT=0x%04x -> (mmio not mapped)\n",
			value & 0xffff);
	}
	return 0;
}

static struct kprobe kp = {
	.symbol_name = "acpi_os_write_port",
	.pre_handler = pre_write_port,
};

static int __init genpmcon_init(void)
{
	int ret;

	pmc_page = ioremap(PMC_PAGE_PHYS, 0x1000);
	if (!pmc_page)
		pr_err("genpmcon: ioremap(0x%lx) failed\n", PMC_PAGE_PHYS);

	ret = register_kprobe(&kp);
	if (ret < 0) {
		pr_err("genpmcon: register_kprobe failed %d\n", ret);
		if (pmc_page)
			iounmap(pmc_page);
		pmc_page = NULL;
		return ret;
	}
	pr_info("genpmcon: loaded (pmc_page=%p)\n", pmc_page);
	return 0;
}

static void __exit genpmcon_exit(void)
{
	unregister_kprobe(&kp);
	if (pmc_page)
		iounmap(pmc_page);
	pr_info("genpmcon: unloaded\n");
}

module_init(genpmcon_init);
module_exit(genpmcon_exit);
