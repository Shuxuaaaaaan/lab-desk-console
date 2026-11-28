#include <windows.h>
#include <cstdint>
#include <cwchar>
#include <cstdlib>
#include "PluginInterface.h"

#pragma pack(push, 1)
struct LabDeskTrafficStatsShm {
    uint32_t magic;
    uint32_t version;
    uint64_t timestamp_ms;
    uint64_t up_speed_bps;
    uint64_t down_speed_bps;
    int32_t cpu_usage;
    int32_t memory_usage;
    int32_t gpu_usage;
    int32_t hdd_usage;
    int32_t cpu_temp;
    int32_t gpu_temp;
    int32_t hdd_temp;
    int32_t mb_temp;
    int32_t cpu_freq_mhz;
    float cpu_power_w;
    float gpu_power_w;
};
#pragma pack(pop)

typedef ITMPlugin* (*FnTMPluginGetInstance)();

static float ParseWatts(const wchar_t* txt) {
    if (!txt || !*txt) return -1.0f;
    // Skip leading whitespace
    while (*txt == L' ' || *txt == L'\t') ++txt;
    if (!((*txt >= L'0' && *txt <= L'9') || *txt == L'-' || *txt == L'.')) {
        return -1.0f;
    }
    wchar_t* endp = nullptr;
    double v = wcstod(txt, &endp);
    if (endp == txt) return -1.0f;
    return static_cast<float>(v);
}

class CLabDeskBridgeItem : public IPluginItem {
public:
    const wchar_t* GetItemName() const override { return L"LabDesk Bridge"; }
    const wchar_t* GetItemId() const override { return L"LabDeskBridgeStatus"; }
    const wchar_t* GetItemLableText() const override { return L"LCD:"; }
    const wchar_t* GetItemValueText() const override { return L"ON"; }
    const wchar_t* GetItemValueSampleText() const override { return L"ON"; }
};

class CLabDeskBridgePlugin : public ITMPlugin {
public:
    CLabDeskBridgePlugin() = default;
    ~CLabDeskBridgePlugin() { CleanupShm(); }

    IPluginItem* GetItem(int index) override {
        return (index == 0) ? &m_item : nullptr;
    }

    void DataRequired() override {
        EnsureShm();
        if (m_pApp) {
            m_data.up_speed_bps = static_cast<uint64_t>(m_pApp->GetMonitorValue(ITrafficMonitor::MI_UP));
            m_data.down_speed_bps = static_cast<uint64_t>(m_pApp->GetMonitorValue(ITrafficMonitor::MI_DOWN));
            m_data.cpu_usage = static_cast<int32_t>(m_pApp->GetMonitorValue(ITrafficMonitor::MI_CPU));
            m_data.memory_usage = static_cast<int32_t>(m_pApp->GetMonitorValue(ITrafficMonitor::MI_MEMORY));
            m_data.gpu_usage = static_cast<int32_t>(m_pApp->GetMonitorValue(ITrafficMonitor::MI_GPU_USAGE));
            m_data.hdd_usage = static_cast<int32_t>(m_pApp->GetMonitorValue(ITrafficMonitor::MI_HDD_USAGE));
            m_data.cpu_temp = static_cast<int32_t>(m_pApp->GetMonitorValue(ITrafficMonitor::MI_CPU_TEMP));
            m_data.gpu_temp = static_cast<int32_t>(m_pApp->GetMonitorValue(ITrafficMonitor::MI_GPU_TEMP));
            m_data.hdd_temp = static_cast<int32_t>(m_pApp->GetMonitorValue(ITrafficMonitor::MI_HDD_TEMP));
            m_data.mb_temp = static_cast<int32_t>(m_pApp->GetMonitorValue(ITrafficMonitor::MI_MAIN_BOARD_TEMP));
            m_data.cpu_freq_mhz = static_cast<int32_t>(m_pApp->GetMonitorValue(ITrafficMonitor::MI_CPU_FREQ));
        }

        // Read CPU/GPU wattage from PowerMonPlugin.dll if loaded in TrafficMonitor process
        HMODULE hPwr = GetModuleHandleW(L"PowerMonPlugin.dll");
        if (hPwr) {
            auto fn = reinterpret_cast<FnTMPluginGetInstance>(GetProcAddress(hPwr, "TMPluginGetInstance"));
            if (fn) {
                ITMPlugin* pPwr = fn();
                if (pPwr) {
                    for (int i = 0; i < 8; ++i) {
                        IPluginItem* item = pPwr->GetItem(i);
                        if (!item) break;
                        const wchar_t* id = item->GetItemId();
                        if (!id) continue;
                        if (wcscmp(id, L"CPUPowerMon") == 0) {
                            m_data.cpu_power_w = ParseWatts(item->GetItemValueText());
                        } else if (wcscmp(id, L"GPUPowerMon") == 0) {
                            m_data.gpu_power_w = ParseWatts(item->GetItemValueText());
                        }
                    }
                }
            }
        }

        FlushToShm();
    }

    void OnMonitorInfo(const MonitorInfo& monitor_info) override {
        EnsureShm();
        m_data.up_speed_bps = monitor_info.up_speed;
        m_data.down_speed_bps = monitor_info.down_speed;
        m_data.cpu_usage = monitor_info.cpu_usage;
        m_data.memory_usage = monitor_info.memory_usage;
        m_data.gpu_usage = monitor_info.gpu_usage;
        m_data.hdd_usage = monitor_info.hdd_usage;
        m_data.cpu_temp = monitor_info.cpu_temperature;
        m_data.gpu_temp = monitor_info.gpu_temperature;
        m_data.hdd_temp = monitor_info.hdd_temperature;
        m_data.mb_temp = monitor_info.main_board_temperature;
        m_data.cpu_freq_mhz = monitor_info.cpu_freq;
        FlushToShm();
    }

    void OnInitialize(ITrafficMonitor* pApp) override {
        m_pApp = pApp;
        EnsureShm();
    }

    const wchar_t* GetInfo(PluginInfoIndex index) override {
        switch (index) {
        case TMI_NAME: return L"LabDesk Hardware Bridge";
        case TMI_DESCRIPTION: return L"Exports TrafficMonitor hardware telemetry and PowerMon wattage via Shared Memory for LabDesk Console.";
        case TMI_AUTHOR: return L"LabDesk Console";
        case TMI_COPYRIGHT: return L"MIT";
        case TMI_VERSION: return L"1.0.0";
        case TMI_URL: return L"";
        default: return L"";
        }
    }

private:
    void EnsureShm() {
        if (m_pShm) return;
        SECURITY_DESCRIPTOR sd;
        InitializeSecurityDescriptor(&sd, SECURITY_DESCRIPTOR_REVISION);
        SetSecurityDescriptorDacl(&sd, TRUE, NULL, FALSE);
        SECURITY_ATTRIBUTES sa{ sizeof(SECURITY_ATTRIBUTES), &sd, FALSE };

        m_hMap = CreateFileMappingW(
            INVALID_HANDLE_VALUE,
            &sa,
            PAGE_READWRITE,
            0,
            sizeof(LabDeskTrafficStatsShm),
            L"Local\\LabDeskTrafficStats"
        );
        if (m_hMap) {
            m_pShm = static_cast<LabDeskTrafficStatsShm*>(
                MapViewOfFile(m_hMap, FILE_MAP_ALL_ACCESS, 0, 0, sizeof(LabDeskTrafficStatsShm))
            );
            if (m_pShm) {
                ZeroMemory(m_pShm, sizeof(LabDeskTrafficStatsShm));
                m_pShm->magic = 0x4C445354u;
                m_pShm->version = 1;
            }
        }
    }

    void FlushToShm() {
        if (!m_pShm) return;
        m_data.magic = 0x4C445354u;
        m_data.version = 1;
        m_data.timestamp_ms = GetTickCount64();
        *m_pShm = m_data;
    }

    void CleanupShm() {
        if (m_pShm) {
            UnmapViewOfFile(m_pShm);
            m_pShm = nullptr;
        }
        if (m_hMap) {
            CloseHandle(m_hMap);
            m_hMap = nullptr;
        }
    }

    ITrafficMonitor* m_pApp = nullptr;
    CLabDeskBridgeItem m_item;
    HANDLE m_hMap = nullptr;
    LabDeskTrafficStatsShm* m_pShm = nullptr;
    LabDeskTrafficStatsShm m_data{ 0x4C445354u, 1, 0, 0, 0, 0, 0, 0, 0, -1, -1, -1, -1, 0, -1.0f, -1.0f };
};

static CLabDeskBridgePlugin g_plugin;

BOOL APIENTRY DllMain(HMODULE hModule, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(hModule);
    }
    return TRUE;
}

extern "C" __declspec(dllexport) ITMPlugin* TMPluginGetInstance() {
    return &g_plugin;
}
