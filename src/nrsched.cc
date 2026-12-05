// SPDX-License-Identifier: GPL-2.0-only
// Setup follows the public 5G-LENA helper workflow; see README for attribution.
#include "age-guard.h"
#include "ns3/antenna-module.h"
#include "ns3/core-module.h"
#include "ns3/internet-module.h"
#include "ns3/mobility-module.h"
#include "ns3/network-module.h"
#include "ns3/nr-module.h"
#include "ns3/seq-ts-header.h"

#include <algorithm>
#include <cmath>
#include <fstream>
#include <limits>
#include <random>
#include <string>
#include <vector>

using namespace ns3;
namespace ns3
{
class NrMacSchedulerOfdmaAgePf : public NrMacSchedulerOfdmaPF
{
  public:
    static TypeId GetTypeId()
    {
        static TypeId tid =
            TypeId("ns3::NrMacSchedulerOfdmaAgePf")
                .SetParent<NrMacSchedulerOfdmaPF>()
                .SetGroupName("Nr")
                .AddConstructor<NrMacSchedulerOfdmaAgePf>()
                .AddAttribute("BudgetMs", "Age normalization scale, not the application timer.",
                              DoubleValue(12), MakeDoubleAccessor(&NrMacSchedulerOfdmaAgePf::m_budget),
                              MakeDoubleChecker<double>(1, 1000))
                .AddAttribute("Strength", "Maximum additive bonus to the PF weight multiplier.",
                              DoubleValue(16), MakeDoubleAccessor(&NrMacSchedulerOfdmaAgePf::m_strength),
                              MakeDoubleChecker<double>(0, 100))
                .AddAttribute("Guarded", "Scale the age bonus by the current wideband MCS.",
                              BooleanValue(false), MakeBooleanAccessor(&NrMacSchedulerOfdmaAgePf::m_guarded),
                              MakeBooleanChecker())
                .AddAttribute("GuardMinMcs", "No age bonus at or below this wideband MCS.",
                              UintegerValue(3), MakeUintegerAccessor(&NrMacSchedulerOfdmaAgePf::m_minMcs),
                              MakeUintegerChecker<uint32_t>(0, 12));
        return tid;
    }

  protected:
    std::function<bool(const UePtrAndBufferReq&, const UePtrAndBufferReq&)>
    GetUeCompareDlFn() const override
    {
        if (m_strength == 0)
        {
            return NrMacSchedulerOfdmaPF::GetUeCompareDlFn();
        }
        return [this](const auto& lhs, const auto& rhs) { return Score(lhs) > Score(rhs); };
    }

  private:
    double Score(const UePtrAndBufferReq& candidate) const
    {
        auto& ue = static_cast<const NrMacSchedulerUeInfoPF&>(*candidate.first);
        const double pf = std::pow(ue.m_potentialTputDl, ue.m_alpha) /
                          std::max(1e-9, ue.m_avgTputDl);
        uint16_t hol = 0;
        for (const auto& [id, group] : ue.m_dlLCG)
        {
            for (const auto lc : group->GetActiveLCIds())
            {
                const auto& cfg = group->GetLC(lc);
                if (cfg->m_resourceType == nr::LogicalChannelConfigListElement_s::QBT_DGBR)
                {
                    hol = std::max(hol, cfg->m_rlcTransmissionQueueHolDelay);
                }
            }
        }
        return pf * slotledger::AgeMultiplier(hol, m_budget, m_strength, m_guarded, ue.m_dlMcs, m_minMcs);
    }
    uint32_t m_minMcs{3};
    bool m_guarded{false};
    double m_budget{12};
    double m_strength{16};
};
NS_OBJECT_ENSURE_REGISTERED(NrMacSchedulerOfdmaAgePf);
}

namespace
{
struct Event
{
    int64_t tx;
    int64_t rx{-1};
    uint32_t size;
};
struct Flow
{
    Ptr<Socket> source;
    Ptr<Socket> sink;
    std::vector<Event> trace;
    uint32_t duplicate{0};
    uint32_t sendError{0};

    void Send(uint32_t bytes)
    {
        SeqTsHeader header;
        header.SetSeq(trace.size());
        auto packet = Create<Packet>(bytes - header.GetSerializedSize());
        packet->AddHeader(header);
        trace.push_back({Simulator::Now().GetMicroSeconds(), -1, bytes});
        if (source->Send(packet) != static_cast<int>(bytes))
        {
            ++sendError;
        }
    }

    void Receive(Ptr<Socket> socket)
    {
        while (auto packet = socket->Recv())
        {
            SeqTsHeader header;
            NS_ABORT_MSG_IF(packet->GetSize() < header.GetSerializedSize(), "Truncated UDP payload");
            const auto size = packet->GetSize();
            packet->RemoveHeader(header);
            const auto seq = header.GetSeq();
            NS_ABORT_MSG_IF(seq >= trace.size(), "Unexpected packet sequence");
            auto& row = trace.at(seq);
            NS_ABORT_MSG_IF(size != row.size || header.GetTs().GetMicroSeconds() != row.tx,
                            "Sequence, timestamp, or payload size does not match sent packet");
            if (row.rx >= 0)
            {
                ++duplicate;
            }
            else
            {
                row.rx = Simulator::Now().GetMicroSeconds();
            }
        }
    }
};
}

int main(int argc, char** argv)
{
    std::string mode = "CostPf", csvPath = "packets.csv", condition = "LOS";
    double bulk = 3, deadline = 20, bias = 16, ageMs = 12, edge = 220;
    uint32_t seed = 1, duration = 1200, burst = 8, minMcs = 3;
    CommandLine cmd(__FILE__);
    cmd.AddValue("mode", "RR, PF, Qos, AgePf or CostPf", mode);
    cmd.AddValue("bulk", "Offered UDP Mb/s per bulk UE", bulk);
    cmd.AddValue("seed", "Paired traffic and ns-3 run number", seed);
    cmd.AddValue("duration", "Traffic window in ms", duration);
    cmd.AddValue("burst", "Real-time packets per 30 ms burst per UE", burst);
    cmd.AddValue("condition", "Force LOS or NLOS for reproducible propagation stress", condition);
    cmd.AddValue("edge", "Edge distance in metres", edge);
    cmd.AddValue("deadline", "Application deadline in ms, exported by the runner", deadline);
    cmd.AddValue("strength", "AgePf maximum priority bonus", bias);
    cmd.AddValue("minMcs", "CostPF no-bonus MCS floor (0..12)", minMcs);
    cmd.AddValue("ageMs", "AgePf age normalization scale in ms", ageMs);
    cmd.AddValue("csv", "Packet CSV output path", csvPath);
    cmd.Parse(argc, argv);
    NS_ABORT_MSG_IF((condition != "LOS" && condition != "NLOS") || (mode != "RR" && mode != "PF" && mode != "Qos" && mode != "AgePf" && mode != "CostPf") ||
                        !(bulk > 0 && bulk <= 100 && edge >= 80 && edge <= 600 &&
                          deadline > 0 && deadline <= 1000 && duration >= 300 && duration <= 10000 &&
                          burst >= 1 && burst <= 100 && seed > 0 && minMcs <= 12),
                    "Invalid experiment settings");
    RngSeedManager::SetSeed(34217);
    RngSeedManager::SetRun(seed);
    std::mt19937 rng(seed);
    Config::SetDefault("ns3::NrRlcUm::MaxTxBufferSize", UintegerValue(512000));

    NodeContainer gnb, ues;
    gnb.Create(1);
    ues.Create(4);
    auto base = CreateObject<ListPositionAllocator>();
    base->Add(Vector(0, 0, 10));
    auto users = CreateObject<ListPositionAllocator>();
    users->Add(Vector(35, 0, 1.5));    // bulk, near
    users->Add(Vector(edge, 0, 1.5));  // bulk, edge
    users->Add(Vector(0, 45, 1.5));    // real-time, near
    users->Add(Vector(0, edge, 1.5));  // real-time, edge
    MobilityHelper mobility;
    mobility.SetMobilityModel("ns3::ConstantPositionMobilityModel");
    mobility.SetPositionAllocator(base);
    mobility.Install(gnb);
    mobility.SetPositionAllocator(users);
    mobility.Install(ues);

    auto nr = CreateObject<NrHelper>();
    auto epc = CreateObject<NrPointToPointEpcHelper>();
    auto beam = CreateObject<IdealBeamformingHelper>();
    beam->SetAttribute("BeamformingMethod", TypeIdValue(DirectPathBeamforming::GetTypeId()));
    nr->SetBeamformingHelper(beam);
    nr->SetEpcHelper(epc);
    nr->SetSchedulerTypeId(TypeId::LookupByName("ns3::NrMacSchedulerOfdma" +
                                               (mode == "CostPf" ? "AgePf" : mode)));
    if (mode == "AgePf" || mode == "CostPf")
    {
        nr->SetSchedulerAttribute("Guarded", BooleanValue(mode == "CostPf"));
        nr->SetSchedulerAttribute("GuardMinMcs", UintegerValue(minMcs));
        nr->SetSchedulerAttribute("BudgetMs", DoubleValue(ageMs));
        nr->SetSchedulerAttribute("Strength", DoubleValue(bias));
    }
    nr->SetSchedulerAttribute("SchedLcAlgorithmType", TypeIdValue(NrMacSchedulerLcQos::GetTypeId()));
    nr->SetGnbDlAmcAttribute("AmcModel", EnumValue(NrAmc::ErrorModel));
    nr->SetGnbUlAmcAttribute("AmcModel", EnumValue(NrAmc::ErrorModel));
    nr->SetDlErrorModel("ns3::NrEesmIrT2");
    nr->SetUlErrorModel("ns3::NrEesmIrT2");
    nr->SetGnbPhyAttribute("Numerology", UintegerValue(0));
    nr->SetGnbPhyAttribute("TxPower", DoubleValue(27));
    for (auto id : {"NGBR_LOW_LAT_EMBB", "DGBR_INTER_SERV_87"})
    {
        nr->SetGnbBwpManagerAlgorithmAttribute(id, UintegerValue(0));
        nr->SetUeBwpManagerAlgorithmAttribute(id, UintegerValue(0));
    }
    for (auto field : {"NumRows", "NumColumns"})
    {
        nr->SetUeAntennaAttribute(field, UintegerValue(1));
        nr->SetGnbAntennaAttribute(field, UintegerValue(1));
    }
    nr->SetUeAntennaAttribute("AntennaElement", PointerValue(CreateObject<IsotropicAntennaModel>()));
    nr->SetGnbAntennaAttribute("AntennaElement", PointerValue(CreateObject<IsotropicAntennaModel>()));

    CcBwpCreator creator;
    CcBwpCreator::SimpleOperationBandConf conf(3.5e9, 5e6, 1);
    auto band = creator.CreateOperationBandContiguousCc(conf);
    auto channel = CreateObject<NrChannelHelper>();
    channel->ConfigureFactories("UMi", condition, "ThreeGpp");
    channel->SetPathlossAttribute("ShadowingEnabled", BooleanValue(false));
    channel->AssignChannelsToBands({band}, NrChannelHelper::INIT_PROPAGATION);
    const auto bwps = CcBwpCreator::GetAllBwps({band});
    const auto gd = nr->InstallGnbDevice(gnb, bwps);
    const auto ud = nr->InstallUeDevice(ues, bwps);
    nr->AssignStreams(ud, 1 + nr->AssignStreams(gd, 1));

    auto [host, hostIp] = epc->SetupRemoteHost("100Gb/s", 2500, MilliSeconds(0));
    InternetStackHelper internet;
    internet.Install(ues);
    auto ips = epc->AssignUeIpv4Address(ud);
    nr->AttachToClosestGnb(ud, gd);

    const int64_t start = 400000;
    const int64_t stop = start + duration * 1000;
    const int64_t spacing = std::llround(1200 * 8 / bulk);
    std::vector<Flow> flows(4);
    for (uint32_t i = 0; i < flows.size(); ++i)
    {
        const uint16_t port = 9100 + i;
        const bool rt = i >= 2;
        auto& f = flows[i];
        f.sink = Socket::CreateSocket(ues.Get(i), UdpSocketFactory::GetTypeId());
        NS_ABORT_MSG_IF(f.sink->Bind(InetSocketAddress(Ipv4Address::GetAny(), port)) != 0,
                        "Could not bind UDP sink");
        f.sink->SetRecvCallback(MakeCallback(&Flow::Receive, &f));
        f.source = Socket::CreateSocket(host, UdpSocketFactory::GetTypeId());
        NS_ABORT_MSG_IF(f.source->Connect(InetSocketAddress(ips.GetAddress(i), port)) != 0,
                        "Could not connect UDP source");
        auto filter = Create<NrEpcTft>();
        NrEpcTft::PacketFilter match;
        match.localPortStart = match.localPortEnd = port;
        filter->Add(match);
        NrGbrQosInformation info;
        info.gbrDl = 1000000;
        NrEpsBearer bearer = rt ? NrEpsBearer(NrEpsBearer::DGBR_INTER_SERV_87, info)
                                : NrEpsBearer(NrEpsBearer::NGBR_LOW_LAT_EMBB);
        nr->ActivateDedicatedEpsBearer(ud.Get(i), bearer, filter);
        if (rt)
        {
            for (int64_t t = start + rng() % 5000; t < stop; t += 30000)
            {
                const int64_t first = t + rng() % 3000;
                for (uint32_t k = 0; k < burst && first + k * 200 < stop; ++k)
                {
                    Simulator::Schedule(MicroSeconds(first + k * 200), &Flow::Send, &f, 180);
                }
            }
        }
        else
        {
            for (int64_t t = start + rng() % spacing; t < stop; t += spacing)
            {
                Simulator::Schedule(MicroSeconds(t), &Flow::Send, &f, 1200);
            }
        }
    }
    // Leave enough time to classify packets sent at the end of the traffic window.
    Simulator::Stop(MicroSeconds(stop) + MilliSeconds(std::ceil(deadline) + 150));
    Simulator::Run();
    std::ofstream out(csvPath);
    NS_ABORT_MSG_IF(!out, "Could not open packet CSV");
    out << "flow,seq,tx_us,rx_us,udp_bytes\n";
    for (uint32_t i = 0; i < flows.size(); ++i)
    {
        const auto& f = flows[i];
        NS_ABORT_MSG_IF(f.sendError || f.duplicate, "Local UDP send error or duplicate receipt");
        for (uint32_t seq = 0; seq < f.trace.size(); ++seq)
        {
            const auto& e = f.trace[seq];
            out << i << ',' << seq << ',' << e.tx << ',' << e.rx << ',' << e.size << '\n';
        }
    }
    out.close();
    NS_ABORT_MSG_IF(!out, "Could not write complete packet CSV");
    Simulator::Destroy();
}
