\name{orange_county_ro}
\alias{orange_county_ro}

\docType{data}

\title{Reverse Osmosis Membrane Fouling Data}

\description{

The Orange County reverse osmosis (RO) dataset contains data collected daily from 21 units of RO membranes from January, 1, 2019 to January 13, 2020. They are categorized into seven banks (a.k.a., arrays) labeled with a letter A to G, and each one is further split into three stages (1 to 3).  The number of membrane elements installed in each stage of the array are 77, 49, and 24, respectively. The purpose of this dataset is to investigate the impact of influent water quality, seasonality, and temperature on membrane fouling in the third stage of each bank.


}

\usage{
data(orange_county_ro) #- loads into working environment
orange_county_ro #- a list of data frames
}

\format{
A list with 21 data frames, each of which have 744 rows. The first three data frames represent bank A, stage 1, stage 2, and stage 3, which can be accessed with \code{orange_county_ro$A01}, \code{orange_county_ro$A02}, and \code{orange_county_ro$A03}, respectively. The next three data frames correspond to bank B, then bank C, and so on.  Data frames for banks A-D and banks F-G have 127 and 116 columns, respectively. Many of the variables across the data frames are similar, with general naming conventions as follows:

\itemize{
\item "conc": concentrate- the dirty or reject water exiting the system
\item "feed": influent- the water entering the system
\item "perm": permeate- the cleaned water exiting the system
\item "ec": conductivity- this measures amount of salt in the water
\item "pf": permeate flow
\item "ff": feed flow
\item "rof": RO feed
\item "rop": RO permeate
\item "tcf": temperature correction factor
\item "afbc": atmospheric fluidized bed combustor
\item "dp": differential pressure
\item "erd": energy recovery device
\item "sf": specific flux
\item "ti": threshold inhibitor

}

A few variables of interest are as follows:
\describe{
\item{\code{date}}{The date at which an observation was recorded}
\item{\code{s3sf}}{Stage 3 specific flux, which decreases with fouling}
\item{\code{rof_toc_avg}}{RO feed total organic carbon concentration, daily average (mg/L)}
\item{\code{cip}}{Clean-in-place (0 = no cleaning, 1 = cleaning)}
\item{\code{dss}}{Days since a cleaning}
\item{\code{days_since_replacement}}{Days since membranes have been replaced}
}
}

\source{
Daily average RO plant performance data 2019-21 from Orange County Water District retrieved by Dr. Han Gu with support from Mehul Patel.

{Example of an RO membrane bank (array) is illustrated in the following figures:}{\cr
    \if{html}{\figure{orange_county_ro_diagram1.png}{options: width="100\%"}}
    \if{latex}{\figure{orange_county_ro_diagram1.pdf}{options: width=7cm}}\cr
    \if{html}{\figure{orange_county_ro_diagram2.png}{options: width="100\%"}}
    \if{latex}{\figure{orange_county_ro_diagram2.pdf}{options: width=7cm}}
}    
}

\examples{
#- select the first unit
unit1 <- orange_county_ro$A01

#- plot the stage 3 specific flux over time (decreases as filter fouls)
plot(unit1$date, 
     unit1$s3sf, 
     type = "l", 
     main = "Filter Group A01 Stage 3 Flux",
     ylab = "Stage 3 Specific Flux", 
     xlab = "Date")

#- overlay points when cleaning occurs
points(unit1$date, unit1$cip - .9, pch = 19, col = "red")

}

\keyword{datasets}
