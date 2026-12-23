// Key on the full original note so a changed assessment never reuses an outdated translation.
export const risksEN = new Map([
  [
    'Общий рынок зависит от качества и ликвидности залогов. После инцидента rsETH в нём возник дефицит WETH.',
    'The shared market relies on collateral quality and liquidity. A WETH shortfall followed the rsETH incident.',
  ],
  [
    'На 22.12.2026 крупнейшие 20 заёмщиков держали 41,5% долга USDT. Многие залоги зависят от цены ETH.',
    'On Dec 22, 2026, the 20 largest borrowers held 41.5% of USDT debt. Much of the collateral depends on the price of ETH.',
  ],
  [
    'Обеспечение DAI добавляет риск. Если нужен USDC или USDT, потребуется обмен.',
    'DAI backing introduces an additional risk. Converting to USDC or USDT requires a swap.',
  ],
  [
    'Важна ликвидность небольшого резерва PYUSD, особенно при крупном выводе.',
    'Check liquidity in this small PYUSD reserve, especially before a large withdrawal.',
  ],
  [
    'Ставка в евро. При пересчёте в доллары возможен убыток из-за движения EUR/USD.',
    'The rate applies to euros. EUR/USD exchange rate movements can cause a loss in dollar terms.',
  ],
  [
    'Сеть второго уровня. Перед выводом на Ethereum учесть доступность моста и задержку.',
    'This is a layer 2 network. Check bridge availability and withdrawal delays before moving funds to Ethereum.',
  ],
  [
    'Это нативный USDC. Важно отличать его от USDC.e и проверять доступную для вывода сумму.',
    'This is native USDC. Distinguish it from USDC.e and check how much is available to withdraw.',
  ],
  [
    'Межсетевой USDT0 зависит от LayerZero. Перед входом проверь условия бонусов.',
    'Cross-chain USDT0 relies on LayerZero. Check bonus terms before depositing.',
  ],
  [
    'Базовый актив — USDT0. Проверь маршрут межсетевого перевода и свободную сумму.',
    'USDT0 is the underlying asset. Check the cross-chain route and available liquidity.',
  ],
  [
    'У V3 и V4 разные резервы и ставки. Проверь доступность вывода именно в V3.',
    'V3 and V4 have different reserves and rates. Confirm withdrawal availability in V3.',
  ],
  [
    'Бонусы могут заметно влиять на доход. Проверь требования и срок их действия.',
    'Rewards can account for a significant share of earnings. Check eligibility and expiry.',
  ],
  [
    'Залог в токенизированных акциях. Рынок открыт в октябре 2026 года. Часть дохода могут давать бонусы.',
    'Tokenized stocks serve as collateral. This market opened in October 2026. Bonuses may contribute to the yield.',
  ],
  [
    'На 21.12.2026 в Main один вкладчик держал около 91% USDT. Доходность и награды относятся к Main. Остаток общий для всего Core.',
    'On Dec 21, 2026, one depositor held about 91% of USDT in Main. Rates and rewards apply to Main. The available balance is shared across Core.',
  ],
  [
    'В начале 23.12.2026 в Core наблюдался нулевой остаток. Смотри свежую ликвидность всего Core и условия вывода в Main.',
    'Early on Dec 23, 2026, no liquidity was available in Core. Check current liquidity across Core and withdrawal terms in Main.',
  ],
  [
    'Молодая сеть. Рынок открыт 16 сентября 2026 года. Общая ликвидность нескольких сегментов.',
    'Young network. The market opened on Sep 16, 2026. Several segments share liquidity.',
  ],
  [
    'Если спрос на займы резко вырастет, вывод крупной суммы может замедлиться.',
    'A sudden increase in borrowing demand could delay large withdrawals.',
  ],
  [
    'При выводе в другой актив учитывай курс USDT и стоимость обмена.',
    'When withdrawing in another asset, account for the USDT exchange rate and swap costs.',
  ],
  [
    'При переводе из Arbitrum в Ethereum важны маршрут и сроки перевода.',
    'Check the route and transfer time when moving from Arbitrum to Ethereum.',
  ],
  [
    'В названии cUSDTv3, но вносится USDT0. Важны работоспособность межсетевого перевода и адрес токена.',
    'The name is cUSDTv3. Deposits use USDT0. Check the bridge status and token address.',
  ],
  [
    'Небольшой резерв. Перед входом проверь, хватит ли средств для выхода всей суммой.',
    'Small reserve. Check whether you could withdraw the full amount before depositing.',
  ],
  [
    'Залог cbBTC создаёт общий риск со Steakhouse Prime в Base. На 23.12.2026 доля этого рынка достигала 93%.',
    'cbBTC collateral creates shared exposure with Steakhouse Prime on Base. This market accounted for 93% of assets on Dec 23, 2026.',
  ],
  [
    'На 23.12.2026 основные залоги — wstETH, cbBTC и WBTC. Два последних зависят от цены BTC.',
    'The main collateral assets on Dec 23, 2026 were wstETH, cbBTC and WBTC. Both cbBTC and WBTC track BTC.',
  ],
  [
    'На 23.12.2026 около 59% средств размещено на рынке под wstETH. Это повышает зависимость от одного залога.',
    'On Dec 23, 2026, about 59% of funds were in a market backed by wstETH. This concentrates exposure to a single collateral asset.',
  ],
  [
    'На 23.12.2026 около 40% средств размещено под kBTC. Проверь срок действия наград PYUSD.',
    'On Dec 23, 2026, about 40% of funds were lent against kBTC. Check when PYUSD rewards expire.',
  ],
  [
    'Часть средств размещена под USDe. Уточни условия начисления бонусов RLUSD и базовую ставку.',
    'Some funds are lent against USDe. Check RLUSD bonus terms and the underlying rate.',
  ],
  [
    'На 23.12.2026 почти 90% средств размещено под syrupUSDG. Бонус в ARB зависит от его цены.',
    'On Dec 23, 2026, nearly 90% of funds were lent against syrupUSDG. The ARB bonus depends on the token price.',
  ],
  [
    'Есть зависимость от залога USDe. Бонус Merkl доступен только при размещении через приложение Robinhood. Доступность из Украины не подтверждена.',
    'There is exposure to USDe collateral. The Merkl bonus requires a deposit through the Robinhood app. Availability in Ukraine is unconfirmed.',
  ],
  [
    'Актив привязан к евро. Для расчётов в долларах учитывай валютный риск.',
    'This asset tracks the euro. Account for exchange rate risk when measuring returns in dollars.',
  ],
  [
    'Общий рынок под cbBTC с Gauntlet Prime в Base. На 23.12.2026 доля этого рынка превышала 98%.',
    'This cbBTC market is shared with Gauntlet Prime on Base. Its share exceeded 98% on Dec 23, 2026.',
  ],
  [
    'На 23.12.2026 около 75% средств размещено под cbBTC и WBTC. Оба зависят от цены BTC.',
    'On Dec 23, 2026, about 75% of funds were lent against cbBTC and WBTC. Both track the price of BTC.',
  ],
  [
    'На 23.12.2026 около 93% средств размещено под weETH. Доход может упасть при отмене бонусов.',
    'On Dec 23, 2026, about 93% of funds were lent against weETH. Yield may drop when rewards end.',
  ],
  [
    'На 23.12.2026 около 85% средств в двух рынках под USDe и mGLO. Проверь текущий состав залогов. Бонус Merkl требует размещения через Coinbase.',
    'On Dec 23, 2026, about 85% of funds were in two markets backed by USDe and mGLO. Check the current collateral mix. The Merkl bonus requires a deposit through Coinbase.',
  ],
  [
    'Вывод зависит от общей ликвидности протокола и текущих лимитов.',
    'Withdrawals depend on overall protocol liquidity and current limits.',
  ],
  [
    'Доступность USDT для вывода нужно сверять с текущими лимитами Fluid.',
    'Check Fluid’s current withdrawal limits when assessing USDT availability.',
  ],
  [
    'При переходе в другую сеть учитывай затраты на перевод и обратный выход.',
    'Account for the cost of moving to another network and transferring funds back.',
  ],
  [
    'Рынок под hBTC запущен в ноябре 2026 года. Важны надёжность Hashi и цена BTC.',
    'The hBTC market launched in November 2026. Exposure includes Hashi reliability and BTC price movements.',
  ],
  [
    'За обозначением fUSDT стоит USDT0. Перед переводом сверь адрес контракта и сеть получения.',
    'fUSDT represents USDT0 here. Check the contract address and receiving network before transferring.',
  ],
  [
    'Есть риск отклонения GHO от доллара. Проверяй валюту и условия бонусов.',
    'GHO can lose its dollar peg. Check the reward currency and eligibility conditions.',
  ],
  [
    'План выхода зависит от ликвидности USDT0 и маршрута перевода.',
    'The exit route depends on USDT0 liquidity and cross-chain transfers.',
  ],
  [
    'Перед крупным вкладом проверь текущий лимит вывода в сети Base.',
    'Check the current withdrawal limit on Base before making a large deposit.',
  ],
  [
    'Доход начисляется в евро. Курсовая разница и стоимость обмена могут перекрыть процент.',
    'Interest accrues in euros. Currency fluctuations and swap costs could outweigh earnings.',
  ],
  [
    'Небольшой рынок. Добавляются риски резервов USDtb и обмена обратно на USDC или USDT.',
    'Small market. Additional risks include USDtb reserves and swapping back to USDC or USDT.',
  ],
  [
    'Базовый сберегательный продукт Sky. Условия меняет управление протокола. Сохраняется риск самого USDS.',
    'Sky’s core savings product. Governance can change terms. The underlying USDS risk remains.',
  ],
  [
    'Тот же механизм дохода. Важна доступность обмена sUSDS в Arbitrum или перевода в Ethereum.',
    'The yield mechanism is the same. Check whether you can swap sUSDS on Arbitrum or bridge to Ethereum.',
  ],
  [
    'Тот же sUSDS через Spark в Base. Это одна позиция с общей зависимостью от Sky.',
    'This is the same sUSDS exposure through Spark on Base. Both rely on Sky.',
  ],
  [
    'Старая программа DAI Savings Rate. Ставка управляется отдельно, для перехода в USDS нужен обмен.',
    'Legacy DAI Savings Rate program. Its rate is managed separately. Moving to USDS requires a swap.',
  ],
  [
    'Награды могут выплачиваться в GROVE. Итог зависит от цены токена и возможности его продать.',
    'Rewards may be paid in GROVE. The result depends on its price and market liquidity.',
  ],
  [
    'Капитал покрывает риски кредитования под SKY. Возможна потеря части вклада и задержка вывода.',
    'Your capital covers the risks of lending against SKY. You may lose part of your deposit or face withdrawal delays.',
  ],
  [
    'Выплаты зависят от системы Spark и USDS. При крупном выводе возможна задержка.',
    'Payments depend on Spark and USDS. Large withdrawals may take longer.',
  ],
  [
    'Часть средств направляется в другие стратегии. Быстрый выход зависит от свободного резерва Spark.',
    'Some funds go to other strategies. A quick exit depends on Spark’s available reserves.',
  ],
  [
    'К рискам Spark добавляются риски сети X Layer и маршрута обратного перевода.',
    'Additional risks include the X Layer network and the return transfer route.',
  ],
  [
    'Депозит в USDT0. Перед входом проверь сеть и доступность обратного обмена.',
    'Deposits use USDT0. Check the network and reverse swap availability before depositing.',
  ],
  [
    'Малый местный объём. Для крупного выхода особенно важен доступный резерв в этой сети.',
    'Limited local volume. For a large withdrawal, pay close attention to the reserve on this network.',
  ],
  [
    'На вывод влияют свободный резерв Spark и ликвидность PYUSD в Ethereum.',
    'Withdrawals depend on Spark’s available reserves and PYUSD liquidity on Ethereum.',
  ],
  [
    'Проверить доступ к сети и вывод USDG. Бонусы в приложении Robinhood здесь не учтены.',
    'Check network access and USDG withdrawals. These figures exclude in-app Robinhood bonuses.',
  ],
  [
    'На небольшом рынке доступная сумма чувствительна к крупному выводу.',
    'Small market. A large withdrawal could sharply reduce available liquidity.',
  ],
  [
    'Небольшой рынок. Проверь свободную сумму и срок действия бонусов в WMON.',
    'Small market. Check available liquidity and when WMON bonuses expire.',
  ],
  [
    'Euler пометил хранилище как устаревшее из-за неплатёжеспособных позиций Stream. Условия погашения уточняй у TelosC.',
    'Euler marked the vault as deprecated because of insolvent Stream positions. Check redemption terms with TelosC.',
  ],
  [
    'Небольшой рынок. Высокая загрузка может затруднить крупный вывод.',
    'Small market. High utilization may restrict large withdrawals.',
  ],
  [
    'Euler пометил хранилище как устаревшее из-за неплатёжеспособных позиций Stream. Проверь возможность вывода.',
    'Euler marked the vault as deprecated because of insolvent Stream positions. Check whether withdrawals are available.',
  ],
  [
    'Проверь статус рынка в Euler и действующие условия бонусов WMON.',
    'Check the market status on Euler and current WMON bonus terms.',
  ],
  [
    'При низкой ставке комиссии и обмен USD0 могут превысить доход.',
    'At low rates, fees and USD0 swap costs may exceed earnings.',
  ],
  [
    'При полной загрузке придётся ждать возврата займов или новых вкладов. Проверь награды в sSUI.',
    'With full utilization, withdrawals must wait for repayments or new deposits. Check sSUI rewards.',
  ],
  [
    'Доходность чувствительна к цене бонусного токена sSUI и срокам программы.',
    'Yield depends on the sSUI reward token price and program duration.',
  ],
  [
    'В залоге PPLUS. Рынок меньше основного, важны цена залога и возможность его продать.',
    'PPLUS serves as collateral. This market is smaller than the main one. Consider collateral price and liquidity.',
  ],
  [
    'Среди залогов eEARN. Перед вкладом проверь свободную сумму и правила бонусов.',
    'Collateral includes eEARN. Check available liquidity and bonus rules before depositing.',
  ],
  [
    'Следи за загрузкой резерва и изменениями цены залогов SOL и BTC.',
    'Monitor reserve utilization and changes in SOL and BTC collateral prices.',
  ],
  [
    'У USDT свой резерв. Крупный вывод зависит от размера и загрузки именно этого рынка.',
    'USDT has a separate reserve. Large withdrawals depend on the size and utilization of that market.',
  ],
  [
    'Займы под syrupUSDC. Выход зависит от возврата кредитов и ликвидности залога.',
    'Loans are backed by syrupUSDC. Withdrawals depend on loan repayments and collateral liquidity.',
  ],
  [
    'Управляемое хранилище. Учитывай срок наград и возможную задержку крупного вывода.',
    'Managed vault. Check when rewards expire and whether large withdrawals may face delays.',
  ],
  [
    'При проверке 23.12.2026 показатели доступности расходились. Сверь вывод на Kamino. Залог ONyc связан с перестрахованием.',
    'Liquidity indicators conflicted at the Dec 23, 2026 review. Verify withdrawals on Kamino. ONyc collateral has exposure to reinsurance.',
  ],
  [
    'При проверке 23.12.2026 показатели доступности расходились. Сверь вывод. У отдельного рынка Fixed 30d другие условия.',
    'Liquidity indicators conflicted at the Dec 23, 2026 review. Verify withdrawals. The separate Fixed 30d market has different terms.',
  ],
  [
    'Динамические лимиты вывода. На 23.12.2026 один адрес держал 34,7% токенов пула.',
    'Withdrawal limits vary. On Dec 23, 2026, a single address held 34.7% of the pool tokens.',
  ],
  [
    'Динамические лимиты на вывод. Средств существенно меньше, чем в jlUSDC.',
    'Withdrawal limits vary. The pool is much smaller than jlUSDC.',
  ],
  [
    'Динамические лимиты вывода. На 23.12.2026 один адрес держал 24,9% токенов пула.',
    'Withdrawal limits vary. On Dec 23, 2026, a single address held 24.9% of the pool tokens.',
  ],
  [
    'USDGO и USDG выпускают отдельно. Проверять условия обмена и лимит вывода.',
    'USDGO and USDG are issued separately. Check conversion terms and withdrawal limits.',
  ],
  [
    'Гибкая ставка. Для первого начисления нужен полный час. Сверьте минимальный остаток и лимиты частичного вывода.',
    'Flexible rate. You need a full hour to earn the first payout. Check the minimum balance and partial withdrawal limits.',
  ],
  [
    'На витрине бонусы могут учитываться. При автообновлении API показывает оценку APR без наград платформы. Сверьте условия в аккаунте.',
    'Advertised rates may include bonuses. Automatic updates use the estimated APR before platform rewards. Check terms in your account.',
  ],
  [
    'Ставка последнего займа до комиссии. Доход Simple Earn зависит от исполнения заявки. С рыночной части дохода биржа удерживает 15%. Вывод могут временно ограничить.',
    'Latest borrowing rate before fees. Simple Earn returns depend on order matching. The exchange deducts 15% from the market-rate portion of earnings. Withdrawals may be temporarily restricted.',
  ],
  [
    'Условное промопредложение. Сверьте статус нового пользователя, квоту и период. Не прибавляйте его повторно к обычной ставке.',
    'Conditional promotion. Check new-user eligibility, quota and duration. Avoid counting the reward twice.',
  ],
  [
    'Годовая ставка до указанного значения без подписки Kraken+. Нужна активация программы. Сверьте ограничения региона и риск самого актива.',
    'Published annual ceiling without Kraken+. Activation is required. Check regional restrictions and underlying asset risks.',
  ],
  [
    'Синтетический доллар. Учитывайте риск обеспечения и хеджирования USDe. Ставка без Kraken+ зависит от региона. Нужна активация программы.',
    'Synthetic dollar. Consider USDe collateral and hedging risks. Rates without Kraken+ depend on your region. Activation is required.',
  ],
  [
    'Витрина объединяет разные сроки и бонусы. Для гибкой ставки проверьте условия в карточке. Проценты возникают при фактической выдаче займа.',
    'The page combines multiple terms and bonuses. Verify the flexible rate on the product page. Interest begins when the loan is funded.',
  ],
  [
    'Оценка гибкой ставки из доступных на витрине предложений. Проценты возникают после выдачи займа. Возможна задержка возврата.',
    'Estimated flexible rate from publicly listed offers. Interest accrues once funds are lent. Repayment may be delayed.',
  ],
  [
    'Синтетический доллар. Учитывайте риск обеспечения и хеджирования USDe. Начисления зависят от выдачи займа, возврат может задержаться.',
    'Synthetic dollar. Consider USDe collateral and hedging risks. Rewards depend on funds being lent. Repayment can be delayed.',
  ],
  [
    'Срочное размещение. Проверьте квоту, регион и правила досрочного выхода. При досрочном выходе можно потерять проценты.',
    'Fixed term. Check quotas, regional availability and early withdrawal rules. Early withdrawal may forfeit interest.',
  ],
  [
    'Публичная ставка без тарифа VIP. При нескольких предложениях указана верхняя граница. Сверьте условия для своего аккаунта.',
    'Public rate without VIP status. Where multiple offers exist, the upper bound is shown. Verify account-specific terms.',
  ],
  [
    'Гибкая и срочная ставки объединены на публичной витрине. Откройте условия гибкого размещения для своего аккаунта.',
    'The public page combines flexible and fixed rates. Check the flexible deposit terms in your account.',
  ],
  [
    'Публичная верхняя граница APR. Уровни и лимиты зависят от аккаунта и размера подписки.',
    'Published APR ceiling. Tier limits depend on your account and subscription amount.',
  ],
  [
    'Условия и квоты зависят от аккаунта. Перед размещением проверьте доступность вывода и региональные ограничения.',
    'Terms and quotas vary by account. Check withdrawal availability and regional restrictions before depositing.',
  ],
  [
    'Список продуктов API привязан к аккаунту. Проверьте квоту, допустимую юрисдикцию и каналы вывода.',
    'The product API is account-specific. Verify your quota, jurisdiction and available withdrawal methods.',
  ],
  [
    'Уточните в Simple Earn наличие гибкого продукта, ставку, лимит и правила вывода для своего региона.',
    'Check Simple Earn for flexible product availability, rates, limits and withdrawal terms in your region.',
  ],
]);
