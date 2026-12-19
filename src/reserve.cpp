// Exact prefix budget in units of 1 / (2 * H * D^2). All arithmetic
// affecting a decision is integer. GCC and Clang provide __int128_t on x86_64.
#include <algorithm>
#include <array>
#include <cstdint>

namespace {
using Wide=__int128_t;
using Line=std::array<Wide,3>;
constexpr int H=4;
constexpr std::int64_t Q=10000000, M=16384;
constexpr Wide D=Wide{Q}*M;
constexpr Wide denom=2*H*D*D;
static_assert(denom%1000000==0);
Wide top(const Line& a){ return std::max({a[0],a[1],a[2]}); }
}

extern "C" int reserve(const std::int64_t* base, const std::int64_t* target,
                       const std::int32_t* truth,int n,int ppm,int shared,
                       std::int32_t* steps,double* health) noexcept {
    if(!base || !target || !truth || !steps || !health || n<1 || n>3000000 ||
       ppm<0 || ppm>1000000 || (shared!=0 && shared!=1)) return 1;
    // At start i, labels through i-2 are known. Indices 0..4 correspond to
    // unsettled targets i-1,...,i+3. Four predictions are added at 1..4.
    std::array<Line,H+1> book{};
    std::array<Wide,H+1> loose{};
    Wide paid=0;
    const Wide credit=denom/1000000*ppm;
    for(int i=0;i<n;++i){
        if(i>=2){
            const int y=truth[i-2];
            if(y<0 || y>=3) return 2;
            paid+=book[0][y];
        }
        if(i){
            for(int j=0;j<H;++j){
                book[j]=book[j+1]; loose[j]=loose[j+1];
            }
            book[H]={}; loose[H]=0;
        }
        std::array<Line,H> slope{};
        std::array<Wide,H> quadratic{};
        for(int j=0;j<H;++j){
            Wide sum_a=0,sum_b=0,linear=0;
            for(int c=0;c<3;++c){
                const int at=3*(H*i+j)+c;
                const Wide a=base[at], b=target[at];
                if(a<0 || a>Q || b<0 || b>Q) return 3;
                sum_a+=a; sum_b+=b;
                const Wide diff=b-a;
                linear+=2*a*M*diff;
                quadratic[j]+=diff*diff;
                slope[j][c]=-2*D*diff;
            }
            if(sum_a!=Q || sum_b!=Q) return 3;
            for(auto& coeff:slope[j]) coeff+=linear;
        }
        const Wide limit=credit*(i+1);
        auto upper=[&](Wide step){
            Wide result=paid+(shared ? top(book[0]):loose[0]);
            for(int j=0;j<H;++j){
                Wide value=quadratic[j]*step*step;
                if(shared){
                    Line temp{};
                    for(int c=0;c<3;++c)
                        temp[c]=book[j+1][c]+step*slope[j][c];
                    value+=top(temp);
                }else{
                    value+=loose[j+1]+step*top(slope[j]);
                }
                result+=value;
            }
            return result;
        };
        if(upper(0)>limit) return 4;
        int lo=0,hi=M;
        while(lo<hi){
            int mid=(lo+hi+1)/2;
            if(upper(mid)<=limit) lo=mid;
            else hi=mid-1;
        }
        const Wide chosen=upper(lo);
        if(chosen>limit || (lo<M && upper(lo+1)<=limit)) return 4;
        steps[i]=lo;
        health[2*i]=static_cast<double>(paid)/static_cast<double>(denom);
        health[2*i+1]=static_cast<double>(chosen)/static_cast<double>(denom);
        for(int j=0;j<H;++j){
            const Wide q=quadratic[j]*lo*lo;
            loose[j+1]+=q+lo*top(slope[j]);
            for(int c=0;c<3;++c)
                book[j+1][c]+=q+lo*slope[j][c];
        }
    }
    return 0;
}
