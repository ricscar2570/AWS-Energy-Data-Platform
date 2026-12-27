// Computational stress test only. No transport, persistence or simulated sleep.
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <vector>
using namespace std;
using Clock = chrono::steady_clock;
int main() {
    constexpr int sensors=10000, cycles=500, periods=cycles*19;
    constexpr int windows=(periods+59)/60;
    constexpr uint64_t arrivals=uint64_t(cycles)*sensors*20;
    vector<uint64_t> seen((uint64_t(sensors)*periods+63)/64);
    vector<uint64_t> sums(windows*sensors);
    vector<int> last(sensors,-1);
    vector<double> latency;
    uint64_t accepted=0, duplicate=0, disorder=0, wh=0;
    auto start=Clock::now();
    for(int cycle=0;cycle<cycles;cycle++) {
        // Each meter has two inverted pairs, then one replay.
        for(int offset : {0,2,1,3,4,5,6,7,8,9,10,12,11,13,14,15,16,17,18,18}) {
            auto tick=Clock::now();
            int t=cycle*19+offset;
            for(int sensor=0;sensor<sensors;sensor++) {
                uint64_t id=uint64_t(t)*sensors+sensor;
                auto &word=seen[id/64];
                uint64_t mask=uint64_t(1)<<(id%64);
                if(word&mask){duplicate++;continue;}
                word|=mask;
                accepted++;
                disorder+=t<last[sensor];
                last[sensor]=max(last[sensor],t);
                sums[t/60*sensors+sensor]+=1+sensor%100+t%60;
            }
            latency.push_back(chrono::duration<double,micro>(Clock::now()-tick).count());
        }
    }
    double elapsed=chrono::duration<double>(Clock::now()-start).count();
    // Independently verify every bucket with the arithmetic-series formula.
    for(int w=0;w<windows;w++)for(int s=0;s<sensors;s++) {
        int n=min(60,periods-60*w);
        auto actual=sums[w*sensors+s];
        if(actual!=uint64_t(n*(1+s%100)+n*(n-1)/2))throw runtime_error("bucket mismatch");
        wh+=actual;
    }
    if(accepted!=95000000||duplicate!=5000000||disorder!=10000000)throw runtime_error("counts");
    sort(latency.begin(),latency.end());
    cout<<"{\"arrivals\":"<<arrivals<<",\"sensors\":"<<sensors<<",\"accepted\":"<<accepted
        <<",\"duplicates\":"<<duplicate<<",\"out_of_order\":"<<disorder<<",\"windows_verified\":"<<sums.size()
        <<",\"wh\":"<<wh<<",\"seconds\":"<<elapsed<<",\"events_per_second\":"<<uint64_t(arrivals/elapsed)
        <<",\"compute_p95_us_per_10000\":"<<latency[latency.size()*95/100-1]<<"}\n";
}
